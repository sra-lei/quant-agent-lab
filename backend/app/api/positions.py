"""持仓接口：手动录入、加仓、卖出（可部分）、清仓后保留历史。

设计要点
--------
* **卖出不删除**：数量减到 0 时状态转 `closed`，记录与流水都保留，供复盘
* **流水为准**：每次买卖写一条 `position_trades`，均价与已实现盈亏由流水滚动计算
* **价格只读外部库**：成交价由用户填（真实成交），行情价只用于展示浮盈
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc

from app.db.models import Position, PositionTrade
from app.db.session import session_scope
from app.repo import positions as repo

router = APIRouter(prefix="/api/positions")


class CreateIn(BaseModel):
    stock_code: str
    stock_name: str = ""
    quantity: int = Field(gt=0)
    price: float = Field(gt=0)
    open_date: str
    stop_loss: float | None = None
    target_price: float | None = None
    fee: float = 0.0
    note: str = ""


class TradeIn(BaseModel):
    quantity: int = Field(gt=0)
    price: float = Field(gt=0)
    trade_date: str
    fee: float = 0.0
    note: str = ""


class UpdateIn(BaseModel):
    stop_loss: float | None = None
    target_price: float | None = None
    note: str | None = None
    stock_name: str | None = None


def _serialize(p: Position) -> dict[str, Any]:
    return {
        "position_id": p.position_id,
        "stock_code": p.stock_code,
        "stock_name": p.stock_name,
        "status": p.status,
        "open_date": p.open_date,
        "avg_cost": round(float(p.avg_cost or 0), 4),
        "quantity": int(p.quantity or 0),
        "initial_quantity": int(p.initial_quantity or 0),
        "realized_pnl": round(float(p.realized_pnl or 0), 2),
        "stop_loss": p.stop_loss,
        "target_price": p.target_price,
        "note": p.note,
        "close_date": p.close_date,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def _get(db, position_id: str) -> Position:
    row = db.get(Position, position_id)
    if row is None:
        raise HTTPException(status_code=404, detail="持仓不存在")
    return row


@router.get("")
def list_positions(status: str = Query(default="all")) -> dict[str, Any]:
    with session_scope() as db:
        q = db.query(Position)
        if status != "all":
            q = q.filter(Position.status == status)
        rows = q.order_by(desc(Position.status == "holding"), desc(Position.created_at)).all()
        items = [_serialize(r) for r in rows]

    codes = sorted({i["stock_code"] for i in items})
    quotes = repo.prices(codes)
    enriched = [repo.enrich(i, quotes.get(i["stock_code"])) for i in items]

    holding = [i for i in enriched if i["status"] == "holding"]
    closed = [i for i in enriched if i["status"] == "closed"]
    market_value = sum(i["market_value"] or 0 for i in holding)
    cost_value = sum(i["cost_value"] or 0 for i in holding)
    unrealized = sum(i["pnl"] or 0 for i in holding)
    today = sum(i["today_pnl"] or 0 for i in holding)
    # 部分卖出后持仓仍在 holding，但已实现盈亏已经产生，必须一起算
    realized = sum(i["realized_pnl"] or 0 for i in enriched)

    return {
        "items": enriched,
        "summary": {
            "holding_count": len(holding),
            "closed_count": len(closed),
            "market_value": round(market_value, 2),
            "cost_value": round(cost_value, 2),
            "unrealized_pnl": round(unrealized, 2),
            "unrealized_pct": round(unrealized / cost_value * 100, 2) if cost_value else None,
            "today_pnl": round(today, 2),
            "realized_pnl": round(realized, 2),
            #: 胜率 = 已清仓中盈利笔数占比，给复盘用
            "closed_win_rate": round(
                sum(1 for i in closed if (i["realized_pnl"] or 0) > 0) / len(closed) * 100, 1
            ) if closed else None,
        },
    }


@router.post("")
def create_position(body: CreateIn) -> dict[str, Any]:
    code = body.stock_code.strip()
    if not (len(code) == 6 and code.isdigit()):
        raise HTTPException(status_code=400, detail="股票代码必须是 6 位数字")

    name = body.stock_name.strip() or repo.names([code]).get(code, code)
    pid = f"pos_{uuid.uuid4().hex[:10]}"
    with session_scope() as db:
        db.add(Position(
            position_id=pid, stock_code=code, stock_name=name, status="holding",
            open_date=body.open_date, avg_cost=body.price, quantity=body.quantity,
            initial_quantity=body.quantity, realized_pnl=0.0,
            stop_loss=body.stop_loss, target_price=body.target_price, note=body.note,
        ))
        db.add(PositionTrade(
            trade_id=f"trd_{uuid.uuid4().hex[:10]}", position_id=pid, side="buy",
            trade_date=body.open_date, price=body.price, quantity=body.quantity,
            fee=body.fee, note="建仓",
        ))
    return {"position_id": pid, "stock_code": code, "stock_name": name}


@router.put("/{position_id}")
def update_position(position_id: str, body: UpdateIn) -> dict[str, Any]:
    with session_scope() as db:
        row = _get(db, position_id)
        if body.stop_loss is not None:
            row.stop_loss = body.stop_loss
        if body.target_price is not None:
            row.target_price = body.target_price
        if body.note is not None:
            row.note = body.note
        if body.stock_name is not None:
            row.stock_name = body.stock_name
        return _serialize(row)


@router.post("/{position_id}/buy")
def add_position(position_id: str, body: TradeIn) -> dict[str, Any]:
    """加仓：按加权平均滚动新的成本价。"""
    with session_scope() as db:
        row = _get(db, position_id)
        if row.status == "closed":
            raise HTTPException(status_code=400, detail="该持仓已清仓，请新建持仓")

        qty_before = int(row.quantity or 0)
        cost_before = float(row.avg_cost or 0)
        qty_after = qty_before + body.quantity
        row.avg_cost = round(
            (cost_before * qty_before + body.price * body.quantity + body.fee) / qty_after, 6
        )
        row.quantity = qty_after
        row.initial_quantity = int(row.initial_quantity or 0) + body.quantity
        db.add(PositionTrade(
            trade_id=f"trd_{uuid.uuid4().hex[:10]}", position_id=position_id, side="buy",
            trade_date=body.trade_date, price=body.price, quantity=body.quantity,
            fee=body.fee, note=body.note or "加仓",
        ))
        return _serialize(row)


@router.post("/{position_id}/sell")
def sell_position(position_id: str, body: TradeIn) -> dict[str, Any]:
    """卖出：可部分。卖完自动转 closed，记录保留。"""
    with session_scope() as db:
        row = _get(db, position_id)
        if row.status == "closed":
            raise HTTPException(status_code=400, detail="该持仓已清仓")
        if body.quantity > int(row.quantity or 0):
            raise HTTPException(
                status_code=400,
                detail=f"卖出数量 {body.quantity} 超过持仓 {row.quantity}",
            )

        cost = float(row.avg_cost or 0)
        realized = (body.price - cost) * body.quantity - body.fee
        row.realized_pnl = round(float(row.realized_pnl or 0) + realized, 4)
        row.quantity = int(row.quantity or 0) - body.quantity
        if row.quantity == 0:
            row.status = "closed"
            row.close_date = body.trade_date

        db.add(PositionTrade(
            trade_id=f"trd_{uuid.uuid4().hex[:10]}", position_id=position_id, side="sell",
            trade_date=body.trade_date, price=body.price, quantity=body.quantity,
            fee=body.fee,
            note=body.note or ("清仓" if row.quantity == 0 else "部分卖出"),
        ))
        return _serialize(row)


@router.get("/{position_id}/trades")
def list_trades(position_id: str) -> list[dict[str, Any]]:
    with session_scope() as db:
        _get(db, position_id)
        rows = (
            db.query(PositionTrade)
            .filter(PositionTrade.position_id == position_id)
            .order_by(PositionTrade.trade_date, PositionTrade.created_at)
            .all()
        )
        return [
            {
                "trade_id": t.trade_id, "side": t.side, "trade_date": t.trade_date,
                "price": t.price, "quantity": t.quantity, "fee": t.fee, "note": t.note,
            }
            for t in rows
        ]


@router.delete("/{position_id}")
def delete_position(position_id: str) -> dict[str, Any]:
    """仅用于误录删除；正常卖出请走 /sell，不要删数据。"""
    with session_scope() as db:
        row = _get(db, position_id)
        db.query(PositionTrade).filter(PositionTrade.position_id == position_id).delete()
        db.delete(row)
    return {"deleted": position_id}
