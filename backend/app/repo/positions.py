"""持仓数据访问：行情补齐 + 成本核算。

持仓本身存在本项目库里；价格从本地行情库只读取用（不复权，与真实成交价同口径）。
"""

from __future__ import annotations

import os
import sqlite3
from typing import Any

import pandas as pd

KDATA = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")
META = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")


def prices(codes: list[str]) -> dict[str, dict[str, Any]]:
    """返回每只股票的最新收盘价、前收盘价与日期。

    停牌股取它自己最后一个交易日的数据，不会因为当天没成交就查不到价格。
    """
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


def enrich(item: dict[str, Any], quote: dict[str, Any] | None) -> dict[str, Any]:
    """给持仓补上现价、市值、浮动盈亏、今日盈亏。"""
    qty = int(item.get("quantity") or 0)
    cost = float(item.get("avg_cost") or 0)
    price = float(quote["price"]) if quote else None
    prev = float(quote["prev_close"]) if quote else None

    cost_value = qty * cost
    market_value = qty * price if price is not None else None
    pnl = (market_value - cost_value) if market_value is not None else None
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
        "pnl": round(pnl, 2) if pnl is not None else None,
        "pnl_pct": round(pnl_pct, 2) if pnl_pct is not None else None,
        "today_pnl": round(today_pnl, 2) if today_pnl is not None else None,
        "to_stop_pct": round(to_stop, 2) if to_stop is not None else None,
    }
