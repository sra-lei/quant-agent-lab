"""日线二买信号的查看与人工跟踪。

数据来源分两层：
* 源信号 —— ``app.repo.er_mai`` 只读直连 ``~/zvt-home/trade_signals.db``
* 我的操作 —— 本应用库的 ``er_mai_watch`` / ``er_mai_daily``

源库不可读时返回 503，而不是空列表——「没有信号」和「读不到数据」必须
在前端可区分，否则数据管道挂了会被误读成市场没机会。
"""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.repo import er_mai
from app.db.models import ErMaiDaily, ErMaiWatch
from app.db.session import session_scope

router = APIRouter(prefix="/api/er-mai", tags=["er-mai"])

VALID_STATUS = ("watch", "held", "closed", "dropped")


# ------------------------------------------------------------------ helpers
def _guard(fn, *args, **kwargs):
    """把源库异常统一转成 503，避免前端把「读失败」当成「没数据」。"""
    try:
        return fn(*args, **kwargs)
    except er_mai.SourceUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"源数据不可用：{exc}") from exc
    except sqlite3.Error as exc:
        raise HTTPException(status_code=503, detail=f"源库读取失败：{exc}") from exc


def _watch_dict(w: ErMaiWatch | None) -> dict[str, Any] | None:
    if w is None:
        return None
    return {
        "id": w.id,
        "status": w.status,
        "entry_date": w.entry_date,
        "entry_price": w.entry_price,
        "stop_loss": w.stop_loss,
        "target_price": w.target_price,
        "position_pct": w.position_pct,
        "note": w.note or "",
        "updated_at": w.updated_at.isoformat(timespec="seconds") if w.updated_at else None,
    }


def _signal_date_of(trade_date: str, code: str) -> str:
    """取该信号的底分型确认日；老数据没有该列时退回信号日。"""
    try:
        conn = er_mai._connect(er_mai.SIGNAL_DB)
    except er_mai.SourceUnavailable:
        return trade_date
    try:
        cols = er_mai._columns(conn, "daily_signals")
        sql = "SELECT %s FROM daily_signals WHERE trade_date = ? AND stock_code = ?" % (
            "signal_date" if "signal_date" in cols else "NULL AS signal_date"
        )
        row = conn.execute(sql, (trade_date, code)).fetchone()
        if row and row["signal_date"]:
            return row["signal_date"]
    except sqlite3.Error:
        pass
    finally:
        conn.close()
    return trade_date


# ------------------------------------------------------------------ 交易日
@router.get("/dates")
def list_dates(limit: int = Query(30, ge=1, le=200)) -> list[dict[str, Any]]:
    items = _guard(er_mai.list_dates, limit)
    if not items:
        return []
    dates = [i["trade_date"] for i in items]
    with session_scope() as db:
        rows = db.query(ErMaiDaily).filter(ErMaiDaily.trade_date.in_(dates)).all()
        meta = {r.trade_date: r for r in rows}
    for it in items:
        # 优先读策略写的快照（每天一个 JSON）；没有才退回 er_mai_daily 表
        snap = er_mai.read_snapshot(it["trade_date"])
        if snap:
            it["status"] = snap.get("status") or ""
            it["pools"] = snap.get("pools") or None
            it["generated_at"] = snap.get("generated_at")
            it["source"] = "snapshot"
            continue
        m = meta.get(it["trade_date"])
        it["status"] = m.status if m else ""
        it["pools"] = (
            {"A": m.pool_a, "B": m.pool_b, "B2": m.pool_b2,
             "C": m.pool_c, "D": m.pool_d, "E": m.pool_e}
            if m
            else None
        )
        it["generated_at"] = None
        it["source"] = "table" if m else ""
    return items


# ------------------------------------------------------------------ 信号列表
@router.get("/signals")
def list_signals(
    date: str | None = None,
    tag: str | None = None,
    min_strength: float | None = None,
    limit: int = Query(200, ge=1, le=1000),
) -> dict[str, Any]:
    if not date:
        dates = _guard(er_mai.list_dates, 1)
        if not dates:
            return {"trade_date": None, "count": 0, "tags": [], "items": []}
        date = dates[0]["trade_date"]

    items = _guard(er_mai.list_signals, date, tag, min_strength, limit)
    codes = [i["code"] for i in items]

    watch_map: dict[str, ErMaiWatch] = {}
    if codes:
        with session_scope() as db:
            rows = (
                db.query(ErMaiWatch)
                .filter(ErMaiWatch.trade_date == date, ErMaiWatch.stock_code.in_(codes))
                .all()
            )
            watch_map = {w.stock_code: w for w in rows}

    for it in items:
        it["watch"] = _watch_dict(watch_map.get(it["code"]))

    return {
        "trade_date": date,
        "count": len(items),
        "tags": _guard(er_mai.all_tags, date),
        "items": items,
    }


@router.get("/signals/recent")
def recent_signals(
    days: int = Query(10, ge=1, le=60),
    limit: int = Query(300, ge=1, le=2000),
) -> dict[str, Any]:
    """跨交易日的策略信号，供「信号 → 策略信号」页使用。"""
    items = _guard(er_mai.recent_signals, days, limit)
    return {"count": len(items), "items": items}


@router.get("/signals/{code}")
def signal_detail(code: str, date: str) -> dict[str, Any]:
    detail = _guard(er_mai.stock_detail, code, date)
    with session_scope() as db:
        w = (
            db.query(ErMaiWatch)
            .filter(ErMaiWatch.trade_date == date, ErMaiWatch.stock_code == code)
            .one_or_none()
        )
        watch = _watch_dict(w)
    sd = _signal_date_of(date, code)
    detail.update(
        {
            "trade_date": date,
            "signal_date": sd,
            "stop_suggest": _guard(er_mai.suggested_stop, code, sd),
            "watch": watch,
        }
    )
    return detail


@router.get("/stop-suggest")
def stop_suggest(code: str, date: str) -> dict[str, Any]:
    sd = _signal_date_of(date, code)
    out = _guard(er_mai.suggested_stop, code, sd)
    out.update({"code": code, "trade_date": date, "signal_date": sd})
    return out


# ------------------------------------------------------------------ 复盘
@router.get("/review")
def review(
    from_date: str | None = Query(None, alias="from"),
    to_date: str | None = Query(None, alias="to"),
    horizon: int = Query(5, ge=1, le=30),
) -> dict[str, Any]:
    return _guard(er_mai.review, from_date, to_date, horizon)


# ------------------------------------------------------------------ 健康
@router.get("/health")
def health() -> dict[str, Any]:
    return _guard(er_mai.health)


# ------------------------------------------------------------------ 关注/持仓
class WatchIn(BaseModel):
    trade_date: str
    stock_code: str
    status: str = "watch"
    entry_date: str | None = None
    entry_price: float | None = None
    #: 留空则按「分型低点 × 0.98」自动生成，之后可手动改
    stop_loss: float | None = None
    target_price: float | None = None
    position_pct: float | None = None
    note: str = ""


class WatchPatch(BaseModel):
    status: str | None = None
    entry_date: str | None = None
    entry_price: float | None = None
    stop_loss: float | None = None
    target_price: float | None = None
    position_pct: float | None = None
    note: str | None = None


@router.get("/watch")
def list_watch(status: str | None = None) -> list[dict[str, Any]]:
    with session_scope() as db:
        q = db.query(ErMaiWatch)
        if status:
            q = q.filter(ErMaiWatch.status == status)
        rows = q.order_by(ErMaiWatch.trade_date.desc(), ErMaiWatch.id.desc()).all()
        items = [
            {
                "id": w.id,
                "trade_date": w.trade_date,
                "code": w.stock_code,
                "name": w.stock_name or "",
                "status": w.status,
                "entry_date": w.entry_date,
                "entry_price": w.entry_price,
                "stop_loss": w.stop_loss,
                "target_price": w.target_price,
                "position_pct": w.position_pct,
                "note": w.note or "",
                "updated_at": w.updated_at.isoformat(timespec="seconds") if w.updated_at else None,
            }
            for w in rows
        ]

    prices = _guard(er_mai.latest_closes, [i["code"] for i in items])
    for it in items:
        price = prices.get(it["code"])
        it["last_price"] = price
        entry = it["entry_price"]
        if price and entry:
            it["pnl_pct"] = round((price / entry - 1) * 100, 2)
        else:
            it["pnl_pct"] = None
        stop = it["stop_loss"]
        it["to_stop_pct"] = round((price / stop - 1) * 100, 2) if price and stop else None
        it["stop_hit"] = bool(price and stop and price <= stop)
    return items


@router.post("/watch")
def create_watch(body: WatchIn) -> dict[str, Any]:
    if body.status not in VALID_STATUS:
        raise HTTPException(status_code=400, detail=f"status 必须是 {VALID_STATUS}")

    sd = _signal_date_of(body.trade_date, body.stock_code)
    suggestion = _guard(er_mai.suggested_stop, body.stock_code, sd)
    stop = body.stop_loss if body.stop_loss is not None else suggestion["stop_loss"]
    name = _guard(er_mai._name_map, [body.stock_code]).get(body.stock_code, "")

    with session_scope() as db:
        existing = (
            db.query(ErMaiWatch)
            .filter(
                ErMaiWatch.trade_date == body.trade_date,
                ErMaiWatch.stock_code == body.stock_code,
            )
            .one_or_none()
        )
        if existing:
            raise HTTPException(status_code=409, detail="该信号已有跟踪记录，请直接编辑")

        w = ErMaiWatch(
            trade_date=body.trade_date,
            stock_code=body.stock_code,
            stock_name=name,
            status=body.status,
            entry_date=body.entry_date,
            entry_price=body.entry_price,
            stop_loss=stop,
            target_price=body.target_price,
            position_pct=body.position_pct,
            note=body.note,
        )
        db.add(w)
        db.flush()
        out = _watch_dict(w)
        out.update(
            {
                "trade_date": w.trade_date,
                "code": w.stock_code,
                "name": w.stock_name,
                "stop_source": "manual" if body.stop_loss is not None else suggestion["source"],
                "fractal_low": suggestion["fractal_low"],
            }
        )
        return out


@router.patch("/watch/{watch_id}")
def update_watch(watch_id: int, body: WatchPatch) -> dict[str, Any]:
    if body.status is not None and body.status not in VALID_STATUS:
        raise HTTPException(status_code=400, detail=f"status 必须是 {VALID_STATUS}")
    with session_scope() as db:
        w = db.get(ErMaiWatch, watch_id)
        if w is None:
            raise HTTPException(status_code=404, detail="跟踪记录不存在")
        for field in ("status", "entry_date", "entry_price", "stop_loss",
                      "target_price", "position_pct", "note"):
            value = getattr(body, field)
            if value is not None:
                setattr(w, field, value)
        db.flush()
        out = _watch_dict(w)
        out.update({"trade_date": w.trade_date, "code": w.stock_code, "name": w.stock_name})
        return out


@router.delete("/watch/{watch_id}")
def delete_watch(watch_id: int) -> dict[str, Any]:
    with session_scope() as db:
        w = db.get(ErMaiWatch, watch_id)
        if w is None:
            raise HTTPException(status_code=404, detail="跟踪记录不存在")
        db.delete(w)
        return {"deleted": watch_id}
