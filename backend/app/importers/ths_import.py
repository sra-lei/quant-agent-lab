"""把解析出的交割单记录写入持仓流水，并按流水重算。

规则
----
* **只写流水**：不直接改 `positions` 的均价/数量/盈亏，插入 `position_trades` 后调用
  `repo.positions.recalc`，与手工录入共用同一套成本口径。
* **按代码归并**：同一代码已有 holding 持仓就追加流水；没有就新建一个持仓。
* **卖出必须有底仓**：导入期内出现「先卖后买」或纯卖出，会跳过并给出原因——
  没有成本基准时硬算出来的已实现盈亏是错的。
* **幂等**：逐笔按「代码+方向+日期+数量+价格+费用」判重，同一份文件重复导入不会翻倍。
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.db.models import Position, PositionTrade
from app.db.session import session_scope
from app.importers.ths_statement import (
    ParsedRow,
    dedupe_key,
    new_position_id,
    new_trade_id,
)
from app.repo import positions as repo

PREVIEW_LIMIT = 300
WARN_LIMIT = 50


def _trade_key(code: str, side: str, trade_date: str, trade_time: str, quantity: int, price: float, fee: float) -> str:
    return f"{code}|{side}|{trade_date}|{trade_time}|{quantity}|{price:.3f}|{fee:.2f}"


def _existing_keys(db) -> tuple[Counter, Counter]:
    """返回 (带时间的精确键, 不带时间的兼容键)。

    兼容键用于早期导入的流水（`trade_time` 为空）：没有它，升级后再导同一份文件
    会判不出重复，把整份成交又插一遍——实测把余额扣成了负数。
    """
    rows = (
        db.query(PositionTrade, Position)
        .join(Position, Position.position_id == PositionTrade.position_id)
        .all()
    )
    exact: Counter = Counter()
    legacy: Counter = Counter()
    for t, p in rows:
        qty, price, fee = int(t.quantity), float(t.price), float(t.fee or 0)
        exact[_trade_key(p.stock_code, t.side, t.trade_date, t.trade_time or "", qty, price, fee)] += 1
        if not (t.trade_time or ""):
            legacy[f"{p.stock_code}|{t.side}|{t.trade_date}|{qty}|{price:.3f}|{fee:.2f}"] += 1
    return exact, legacy


def apply_import(
    rows: list[ParsedRow],
    warnings: list[str] | None = None,
    skipped: list[dict[str, Any]] | None = None,
    *,
    dry_run: bool = True,
) -> dict[str, Any]:
    notes = list(warnings or [])
    skipped_rows = list(skipped or [])

    with session_scope() as db:
        existing, legacy = _existing_keys(db)
        open_positions: dict[str, Position] = {
            p.stock_code: p
            for p in db.query(Position)
            .filter(Position.status == "holding")
            .order_by(Position.created_at)
            .all()
        }
        #: 模拟过程中的可用数量，防止「卖出超过持仓」被写进去
        running_qty: dict[str, int] = {p.position_id: int(p.quantity or 0) for p in open_positions.values()}
        name_map = repo.names(sorted({r.stock_code for r in rows}))

        preview: list[dict[str, Any]] = []
        touched: list[str] = []
        created: list[str] = []
        imported = duplicates = skipped_sells = 0

        for row in rows:
            key = dedupe_key(row)
            key_legacy = f"{row.stock_code}|{row.side}|{row.trade_date}|{row.quantity}|{row.price:.3f}|{row.fee:.2f}"

            # 用计数器而不是集合：交割单里同一时刻、同价同量的两笔（如 15:00:00 的
            # 两笔 1000 股卖出）是真实的两笔，必须都导进来；而整份文件重复导入时
            # 计数会被逐条消耗掉，仍然全部判为重复。
            if existing.get(key, 0) > 0:
                existing[key] -= 1
                is_duplicate = True
            elif row.trade_time and legacy.get(key_legacy, 0) > 0:
                legacy[key_legacy] -= 1
                is_duplicate = True
            else:
                is_duplicate = False

            if is_duplicate:
                duplicates += 1
                preview.append(
                    {
                        "trade_date": row.trade_date,
                        "stock_code": row.stock_code,
                        "stock_name": row.stock_name,
                        "side": row.side,
                        "quantity": row.quantity,
                        "price": row.price,
                        "fee": row.fee,
                        "action": "duplicate",
                        "note": "已存在相同流水",
                    }
                )
                continue

            pos = open_positions.get(row.stock_code)

            if row.side == "sell" and pos is None:
                # 文件开始前就没有这只票的任何买入：没有持仓可减，也没有成本可算
                reason = "没有对应持仓（导入区间内没有买入记录）"
                notes.append(f"{row.stock_code} {row.trade_date} 卖出 {row.quantity} 股被跳过：{reason}")
                skipped_sells += 1
                preview.append(
                    {
                        "trade_date": row.trade_date,
                        "stock_code": row.stock_code,
                        "stock_name": row.stock_name,
                        "side": row.side,
                        "quantity": row.quantity,
                        "price": row.price,
                        "fee": row.fee,
                        "action": "skipped",
                        "note": reason,
                    }
                )
                continue

            if row.side == "sell" and running_qty.get(pos.position_id, 0) < row.quantity:
                # 卖出里包含交割单开始之前就持有的股份：照常减仓，但不为这部分造假利润
                gap = row.quantity - running_qty.get(pos.position_id, 0)
                notes.append(
                    f"{row.stock_code} {row.trade_date} 卖出 {row.quantity} 股中有 {gap} 股"
                    f"属于交割单开始前的持仓，成本未知，未计入盈亏"
                )

            action = "add_trade"
            if pos is None:
                action = "new_position"
                if dry_run:
                    pos = Position(
                        position_id=f"pending_{row.stock_code}",
                        stock_code=row.stock_code,
                        stock_name=row.stock_name or name_map.get(row.stock_code, ""),
                        status="holding",
                        open_date=row.trade_date,
                        avg_cost=0.0,
                        quantity=0,
                        initial_quantity=0,
                        realized_pnl=0.0,
                        note="交割单导入",
                    )
                else:
                    pos = Position(
                        position_id=new_position_id(),
                        stock_code=row.stock_code,
                        stock_name=row.stock_name or name_map.get(row.stock_code, ""),
                        status="holding",
                        open_date=row.trade_date,
                        avg_cost=0.0,
                        quantity=0,
                        initial_quantity=0,
                        realized_pnl=0.0,
                        note="交割单导入",
                    )
                    db.add(pos)
                    db.flush()
                    created.append(pos.position_id)
                open_positions[row.stock_code] = pos
                running_qty.setdefault(pos.position_id, 0)

            if not dry_run:
                db.add(
                    PositionTrade(
                        trade_id=new_trade_id(),
                        position_id=pos.position_id,
                        side=row.side,
                        trade_date=row.trade_date,
                        trade_time=row.trade_time,
                        price=row.price,
                        quantity=row.quantity,
                        fee=row.fee,
                        note=row.note,
                    )
                )

            running_qty[pos.position_id] = running_qty.get(pos.position_id, 0) + (
                row.quantity if row.side == "buy" else -row.quantity
            )
            imported += 1
            if pos.position_id not in touched:
                touched.append(pos.position_id)
            preview.append(
                {
                    "trade_date": row.trade_date,
                    "stock_code": row.stock_code,
                    "stock_name": row.stock_name,
                    "side": row.side,
                    "quantity": row.quantity,
                    "price": row.price,
                    "fee": row.fee,
                    "action": action,
                    "note": "新建持仓" if action == "new_position" else "追加流水",
                }
            )

        if not dry_run:
            # SessionLocal 是 autoflush=False：不 flush 的话重算查不到刚插入的流水，
            # 会算出「有持仓但数量/成本为 0」的假结果
            db.flush()
            for pid in touched:
                row_pos = db.get(Position, pid)
                if row_pos is not None:
                    repo.recalc(db, row_pos)

        return {
            "dry_run": dry_run,
            "summary": {
                "total_rows": len(rows),
                "imported": imported,
                "duplicate": duplicates,
                "skipped": skipped_sells + len(skipped_rows),
                "created_positions": len(created),
                "affected_positions": len(touched),
                "buy": sum(1 for r in rows if r.side == "buy"),
                "sell": sum(1 for r in rows if r.side == "sell"),
                "amount": round(sum(r.amount for r in rows), 2),
            },
            "preview": preview[:PREVIEW_LIMIT],
            "preview_truncated": len(preview) > PREVIEW_LIMIT,
            "skipped_rows": skipped_rows[:PREVIEW_LIMIT],
            "warnings": notes[:WARN_LIMIT],
            "affected_position_ids": touched,
        }
