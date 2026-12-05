"""中枢突破回测（事件型信号）。

缠论里的「中枢」是一段震荡区间（下沿 y0、上沿 y1）。价格**首次站上中枢上沿**，
代表震荡结束、方向选择向上，是比分型更强一级的信号。

判定（每只票、每个交易日）：
  1. y0 / y1 有效（非空且 y1 > y0）
  2. 当日收盘 > y1
  3. 前一日收盘 <= 前一日 y1        ← 必须是「首次」突破，不是一直在上面
  4. 突破幅度 close/y1 - 1 <= max_break_pct（默认 5%，避免追高）

执行：信号日 T+1 开盘买入，持有 N 个交易日按收盘卖出，每组信号等权。
对照：同样的交易日、同样的买卖规则，随机选同样数量的股票。
"""

from __future__ import annotations

import os
import random
import sqlite3
from typing import Any

import numpy as np
import pandas as pd

ZEN = os.path.expanduser("~/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db")


def load_panel(start: str, end: str) -> pd.DataFrame:
    conn = sqlite3.connect(f"file:{ZEN}?mode=ro", uri=True)
    try:
        df = pd.read_sql_query(
            "SELECT entity_id, substr(timestamp,1,10) AS d, open, close, "
            "current_zhongshu_y0 AS y0, current_zhongshu_y1 AS y1 "
            "FROM stock_1d_zen_factor WHERE substr(timestamp,1,10) BETWEEN ? AND ?",
            conn, params=(start, end))
    finally:
        conn.close()
    for col in ("open", "close", "y0", "y1"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("float32")
    return df.sort_values(["entity_id", "d"])


def build_signals(panel: pd.DataFrame, max_break_pct: float,
                  confirm_days: int = 3, lookback: int = 5,
                  min_box_days: int = 10) -> pd.DataFrame:
    """首次突破中枢上沿。

    「首次」不能只看前一天——中枢边界 y1 每天都在变，只比前一日会反复触发。
    这里要求：突破前 lookback 个交易日里，至少有 confirm_days 天收盘在 y1 之下，
    说明确实是「从箱体里上来」，而不是一直在上方。
    """
    below = (panel["close"] <= panel["y1"]).astype("float32")
    was_below = below.groupby(panel["entity_id"], sort=False).transform(
        lambda s: s.rolling(lookback, min_periods=lookback).sum().shift(1)
    )

    # 中枢必须「成型」：同一组 (y0, y1) 连续存在 >= min_box_days 根 K 线
    box_key = panel["y0"].astype(str) + "_" + panel["y1"].astype(str)
    run_len = box_key.groupby(panel["entity_id"], sort=False).transform(
        lambda s: s.groupby((s != s.shift()).cumsum()).cumcount() + 1
    )

    valid = panel["y0"].notna() & panel["y1"].notna() & (panel["y1"] > panel["y0"])
    broke = panel["close"] > panel["y1"]
    near = (panel["close"] / panel["y1"] - 1) <= max_break_pct
    in_box_before = was_below >= confirm_days
    matured = run_len >= min_box_days
    mask = valid & broke & near & in_box_before & matured & panel["close"].notna()
    return panel.loc[mask, ["entity_id", "d", "close", "y1"]].copy()


def cohort_returns(sig: pd.DataFrame, panel: pd.DataFrame, hold: int) -> list[float]:
    """每个信号日的所有信号等权作为一组，T+1 开盘买、持有 hold 日收盘卖。"""
    dates = sorted(panel["d"].unique())
    pos = {d: i for i, d in enumerate(dates)}
    op = panel.pivot_table(index="d", columns="entity_id", values="open", aggfunc="last")
    cl = panel.pivot_table(index="d", columns="entity_id", values="close", aggfunc="last")
    rets: list[float] = []
    for d, g in sig.groupby("d"):
        i = pos.get(d, -1)
        if i < 0 or i + 1 + hold - 1 >= len(dates):
            continue
        d_entry = dates[i + 1]
        d_exit = dates[i + hold]
        eids = [e for e in g.entity_id if e in op.columns]
        if not eids:
            continue
        p0 = op.loc[d_entry, eids]
        p1 = cl.loc[d_exit, eids]
        ok = p0.notna() & p1.notna() & (p0 > 0)
        if ok.sum() == 0:
            continue
        rets.append(float((p1[ok] / p0[ok] - 1).mean()))
    return rets


def metrics(rets: list[float]) -> dict[str, Any]:
    if not rets:
        return {"periods": 0}
    r = np.array(rets)
    eq = np.cumprod(1 + r)
    peak = np.maximum.accumulate(eq)
    return {
        "periods": len(r),
        "avg": float(r.mean() * 100),
        "win_rate": float((r > 0).mean() * 100),
        "total": float((eq[-1] - 1) * 100),
        "mdd": float(((eq - peak) / peak).min() * 100),
    }


def run(start="2025-01-02", end="2026-12-04", hold=10, max_break_pct=0.05, permutations=50):
    panel = load_panel(start, end)
    sig = build_signals(panel, max_break_pct)
    if sig.empty:
        return {"error": "无信号", "signals": 0}

    rets = cohort_returns(sig, panel, hold)
    base = metrics(rets)

    # 随机对照：同样的信号日，随机选同样数量的票
    dates = sorted(panel["d"].unique())
    pos = {d: i for i, d in enumerate(dates)}
    op = panel.pivot_table(index="d", columns="entity_id", values="open", aggfunc="last")
    cl = panel.pivot_table(index="d", columns="entity_id", values="close", aggfunc="last")
    universe = list(op.columns)
    rng = random.Random(20261205)
    totals, means, wins = [], [], []
    for _ in range(permutations):
        rr = []
        for d, g in sig.groupby("d"):
            i = pos.get(d, -1)
            if i < 0 or i + 1 + hold - 1 >= len(dates):
                continue
            eids = rng.sample(universe, min(len(g), len(universe)))
            p0 = op.loc[dates[i + 1], eids]
            p1 = cl.loc[dates[i + hold], eids]
            ok = p0.notna() & p1.notna() & (p0 > 0)
            if ok.sum():
                rr.append(float((p1[ok] / p0[ok] - 1).mean()))
        m = metrics(rr)
        if m.get("periods"):
            totals.append(m["total"]); means.append(m["avg"]); wins.append(m["win_rate"])

    t = np.array(totals) if totals else np.array([np.nan])
    return {
        "signals": int(len(sig)),
        "signal_days": int(sig["d"].nunique()),
        "hold": hold,
        "max_break_pct": max_break_pct,
        "metrics": base,
        "random": {
            "mean_total": float(np.nanmean(t)),
            "p5": float(np.nanpercentile(t, 5)),
            "p95": float(np.nanpercentile(t, 95)),
            "percentile": float(np.nanmean(t < base.get("total", 0)) * 100),
            "mean_avg": float(np.mean(means)) if means else None,
            "mean_win": float(np.mean(wins)) if wins else None,
        },
        "per_day": sig.groupby("d").size().describe().to_dict(),
    }
