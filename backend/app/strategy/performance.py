"""策略历史表现：让信号页能回答「这类信号历史上怎么样」。

两种口径，必须分开标注，不能混着比：

- `signal`（笔）：事件型策略。每一条历史信号单独算一次前瞻收益（T+1 开盘买、持有 N 日收盘卖）。
- `period`（周期）：排序型策略。复用回测引擎的调仓周期结果（每期等权组合的收益）。

结果落 `strategy_performance` 表，由 CLI 刷新：

    python3 -m app.strategy.performance
"""

from __future__ import annotations

import json
import math
import os
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

RAW_DB = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")
SIGNALS_DB = os.path.expanduser("~/zvt-home/trade_signals.db")

#: 事件型策略的回看区间（数据量可控，几十秒内算完）
EVENT_START = "2026-01-01"
HOLDS = (5, 10)


def _eid(code: str) -> str:
    return f"stock_{'sh' if code[:1] in ('6', '5') else 'sz'}_{code}"


def _price_panel(start: str, end: str) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    conn = sqlite3.connect(f"file:{RAW_DB}?mode=ro", uri=True)
    try:
        df = pd.read_sql_query(
            "SELECT substr(timestamp,1,10) AS d, entity_id, open, close "
            "FROM stock_1d_kdata WHERE substr(timestamp,1,10) BETWEEN ? AND ?",
            conn, params=(start, end))
    finally:
        conn.close()
    o = df.pivot_table(index="d", columns="entity_id", values="open", aggfunc="last").sort_index()
    c = df.pivot_table(index="d", columns="entity_id", values="close", aggfunc="last").sort_index()
    return o, c, list(c.index)


def _stats(rets: list[float]) -> dict[str, Any]:
    if not rets:
        return {"sample_n": 0, "win_rate": None, "mean_ret": None, "median_ret": None}
    arr = np.array(rets, dtype=float)
    return {
        "sample_n": int(arr.size),
        "win_rate": round(float((arr > 0).mean() * 100), 2),
        "mean_ret": round(float(arr.mean() * 100), 3),
        "median_ret": round(float(np.median(arr) * 100), 3),
    }


def _forward(signals: list[tuple[str, str]], hold: int,
             o: pd.DataFrame, c: pd.DataFrame, dates: list[str]) -> list[float]:
    pos = {d: i for i, d in enumerate(dates)}
    out: list[float] = []
    for sig_date, code in signals:
        i = pos.get(sig_date)
        if i is None or i + hold >= len(dates):
            continue
        eid = _eid(code)
        if eid not in c.columns:
            continue
        try:
            p0 = float(o.at[dates[i + 1], eid])
            p1 = float(c.at[dates[i + hold], eid])
        except (KeyError, TypeError, ValueError):
            continue
        if not (p0 > 0) or math.isnan(p0) or math.isnan(p1):
            continue
        out.append(p1 / p0 - 1)
    return out


# ------------------------------------------------------------------ 事件型信号
def _ermai_signals(start: str) -> list[tuple[str, str]]:
    conn = sqlite3.connect(f"file:{SIGNALS_DB}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT DISTINCT trade_date, stock_code FROM daily_signals WHERE trade_date >= ?",
            (start,),
        ).fetchall()
    finally:
        conn.close()
    return [(d, c) for d, c in rows]


def _zhongshu_signals(start: str, end: str) -> list[tuple[str, str]]:
    from app.strategy import zhongshu as zs

    panel = zs.load_panel(start, end)
    if panel.empty:
        return []
    sig = zs.build_signals(panel, max_break_pct=0.05, confirm_days=3, lookback=5, min_box_days=10)
    return [(d, e.split("_")[-1]) for d, e in zip(sig["d"], sig["entity_id"])]


# ------------------------------------------------------------------ 排序型（周期）
def _latest_period_metrics(kind: str) -> dict[str, Any] | None:
    from app.db.models import StrategyRun
    from app.db.session import session_scope

    with session_scope() as db:
        row = (
            db.query(StrategyRun)
            .filter(StrategyRun.kind == kind, StrategyRun.status == "ok")
            .order_by(StrategyRun.created_at.desc())
            .first()
        )
        if row is None:
            return None
        return {"metrics": row.metrics or {}, "random": row.random_ctl or {},
                "params": row.params or {}, "created_at": str(row.created_at)}


def refresh() -> list[dict[str, Any]]:
    """重算并写入 strategy_performance；返回写入的行。"""
    from app.db.models import StrategyPerformance
    from app.db.session import init_db, session_scope

    init_db()
    today = date.today().isoformat()
    end = today
    o, c, dates = _price_panel(EVENT_START, (date.fromisoformat(today) + timedelta(days=20)).isoformat())
    rows: list[dict[str, Any]] = []

    event_sources = {
        "ermai": lambda: _ermai_signals(EVENT_START),
        "zhongshu": lambda: _zhongshu_signals(EVENT_START, today),
    }
    for strategy, loader in event_sources.items():
        signals = loader()
        for hold in HOLDS:
            st = _stats(_forward(signals, hold, o, c, dates))
            if not st["sample_n"]:
                continue
            rows.append({
                "strategy": strategy, "basis": "signal", "hold": hold,
                "start_date": EVENT_START, "end_date": today,
                "note": f"逐笔前瞻收益：T+1 开盘买、持有 {hold} 个交易日收盘卖",
                **st,
            })

    for kind in ("reversal", "momentum", "lowvol"):
        data = _latest_period_metrics(kind)
        if not data:
            continue
        created = str(data.get("created_at") or "")
        m = data["metrics"]
        holds = int((data.get("params") or {}).get("hold") or 5)
        rows.append({
            "strategy": kind, "basis": "period", "hold": holds,
            "start_date": (data.get("params") or {}).get("start"),
            "end_date": (data.get("params") or {}).get("end"),
            "sample_n": int(m.get("periods") or 0),
            "win_rate": round(float(m.get("win_rate") or 0), 2),
            "mean_ret": round(float(m.get("avg") or 0), 3),
            "median_ret": None,
            "note": f"回测周期口径（每 {holds} 个交易日调仓一次，等权）；随机对照均值 "
                    f"{(data.get('random') or {}).get('mean_avg', 0):.3f}%，最近运行 {created[:19]}",
        })

    with session_scope() as db:
        db.query(StrategyPerformance).delete(synchronize_session=False)
        for r in rows:
            db.add(StrategyPerformance(**r))
    return rows


def main() -> None:
    rows = refresh()
    print(json.dumps({"updated": len(rows), "rows": rows}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
