"""持仓数据访问：行情补齐 + 成本核算。

持仓本身存在本项目库里；价格从本地行情库只读取用（不复权，与真实成交价同口径）。
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

import pandas as pd

from app.config import settings

KDATA = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")
META = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")


def prices(codes: list[str]) -> dict[str, dict[str, Any]]:
    """返回每只股票的现价与前收盘价。

    优先用复要全市场快照（盘中就是实时价），拿不到的再回退本地日线库
    （停牌股会落到它自己最后一个交易日）。
    """
    if not codes:
        return {}

    live: dict[str, dict[str, Any]] = {}
    try:
        from app.repo import fuyao

        if fuyao.configured():
            live = fuyao.snapshot_prices(codes)
    except Exception:  # noqa: BLE001 - 实时源异常不能拖垮持仓页
        live = {}

    missing = [c for c in codes if c not in live]
    local = _local_prices(missing) if missing else {}
    return {**local, **live}


def _local_prices(codes: list[str]) -> dict[str, dict[str, Any]]:
    """本地日线库的收盘价（复要不可用时的兜底）。"""
    if not codes:
        return {}
    marks = ",".join("?" * len(codes))
    conn = sqlite3.connect(f"file:{KDATA}?mode=ro", uri=True)
    try:
        latest = conn.execute("SELECT MAX(timestamp) FROM stock_1d_kdata").fetchone()[0]
        if not latest:
            return {}
        start = (pd.Timestamp(latest) - pd.Timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S")
        rows = conn.execute(
            f"SELECT code, timestamp, close FROM stock_1d_kdata "
            f"WHERE code IN ({marks}) AND timestamp >= ? ORDER BY code, timestamp",
            [*codes, start],
        ).fetchall()
    finally:
        conn.close()

    out: dict[str, dict[str, Any]] = {}
    for code, ts, close in rows:
        item = out.setdefault(str(code), {"code": str(code), "dates": [], "closes": []})
        item["dates"].append(str(ts)[:10])
        item["closes"].append(float(close))
    for code, item in out.items():
        closes = item.pop("closes")
        dates = item.pop("dates")
        item["price"] = closes[-1]
        item["prev_close"] = closes[-2] if len(closes) > 1 else closes[-1]
        item["date"] = dates[-1]
    return out


def names(codes: list[str]) -> dict[str, str]:
    if not codes:
        return {}
    marks = ",".join("?" * len(codes))
    try:
        conn = sqlite3.connect(f"file:{META}?mode=ro", uri=True)
        try:
            rows = conn.execute(f"SELECT code, name FROM stock WHERE code IN ({marks})", codes).fetchall()
            return {str(c): str(n) for c, n in rows}
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return {}


#: 卖出成本（与券商/同花顺口径对齐，可按需调整）：
#: 印花税千分之 0.5（卖出单边）、佣金万分之 1（最低 5 元）、过户费万分之 0.1
STAMP_DUTY = 0.0005
COMMISSION_RATE = 0.0001
COMMISSION_MIN = 5.0
TRANSFER_FEE = 0.00001


def est_sell_fee(market_value: float) -> float:
    """预估卖出才能拿到的净额要扣的费用（印花税 + 佣金 + 过户费）。"""
    if market_value <= 0:
        return 0.0
    commission = max(COMMISSION_MIN, market_value * COMMISSION_RATE)
    return round(market_value * (STAMP_DUTY + TRANSFER_FEE) + commission, 2)


def enrich(item: dict[str, Any], quote: dict[str, Any] | None) -> dict[str, Any]:
    """给持仓补上现价、市值、浮动盈亏、今日盈亏。

    浮动盈亏给两个口径：
    - `pnl_gross`：市值 − 成本（不动手卖出去时的账面盈亏）
    - `pnl`：再扣掉预估卖出费用（同花顺/券商的「浮动盈亏」通常是这个口径）
    """
    qty = int(item.get("quantity") or 0)
    cost = float(item.get("avg_cost") or 0)
    price = float(quote["price"]) if quote else None
    prev = float(quote["prev_close"]) if quote else None

    cost_value = qty * cost
    market_value = qty * price if price is not None else None
    pnl_gross = (market_value - cost_value) if market_value is not None else None
    fee = est_sell_fee(market_value) if market_value is not None else None
    pnl = (pnl_gross - fee) if (pnl_gross is not None and fee is not None) else None
    pnl_pct = (pnl / cost_value * 100) if pnl is not None and cost_value else None
    today_pnl = qty * (price - prev) if price is not None and prev is not None else None
    to_stop = ((price / float(item["stop_loss"]) - 1) * 100
               if price is not None and item.get("stop_loss") else None)

    return {
        **item,
        "price": price,
        "prev_close": prev,
        "price_date": quote["date"] if quote else None,
        "cost_value": round(cost_value, 2),
        "market_value": round(market_value, 2) if market_value is not None else None,
        "est_sell_fee": fee,
        "pnl_gross": round(pnl_gross, 2) if pnl_gross is not None else None,
        "pnl": round(pnl, 2) if pnl is not None else None,
        "pnl_pct": round(pnl_pct, 2) if pnl_pct is not None else None,
        "today_pnl": round(today_pnl, 2) if today_pnl is not None else None,
        "to_stop_pct": round(to_stop, 2) if to_stop is not None else None,
    }

def recalc(db, row) -> None:
    """按全部流水重算持仓的均价、数量、已实现盈亏与状态。

    流水是唯一事实来源：改过任意一笔手续费、或从交割单批量导入后调用它，
    派生值自动归位，不需要手工修补均价或盈亏。
    """
    from app.db.models import PositionTrade  # 局部导入，避免 repo 层与 models 循环依赖

    trades = (
        db.query(PositionTrade)
        .filter(PositionTrade.position_id == row.position_id)
        .order_by(PositionTrade.trade_date, PositionTrade.trade_time, PositionTrade.created_at)
        .all()
    )
    qty, avg, realized, initial = 0, 0.0, 0.0, 0
    last_sell_date: str | None = None
    for t in trades:
        if t.side == "buy":
            new_qty = qty + t.quantity
            fee_part = (t.fee or 0.0) if settings.position_cost_includes_fee else 0.0
            avg = (avg * qty + t.price * t.quantity + fee_part) / new_qty if new_qty else 0.0
            qty = new_qty
            initial += t.quantity
        else:
            # 卖出可能包含「交割单开始之前就持有」的股份，那部分成本未知：
            # 只对能对上已知持仓的部分计盈亏，其余只减数量，避免凭空造出利润
            matched = min(t.quantity, qty)
            if matched > 0:
                fee_part = (t.fee or 0.0) * matched / t.quantity
                realized += (t.price - avg) * matched - fee_part
            qty = max(qty - t.quantity, 0)
            last_sell_date = t.trade_date

    row.avg_cost = round(avg, 3)
    row.quantity = max(qty, 0)
    row.initial_quantity = initial
    row.realized_pnl = round(realized, 4)
    if row.quantity == 0:
        row.status = "closed"
        row.close_date = last_sell_date
    else:
        row.status = "holding"
        row.close_date = None
