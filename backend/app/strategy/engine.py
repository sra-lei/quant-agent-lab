"""策略回测引擎（只读本地行情库）。

设计原则
--------
* **不复制数据**：直接只读打开 `em_stock_1d_hfq_kdata.db`，与 repo 层同口径
* **横截面优先**：当前策略都是"同日排序取前/后 N%"，不是择时信号
* **自带随机对照**：每次回测都跑 N 次随机选股，给出策略的百分位，避免自欺
* **同步执行**：单次回测 3–10 秒，够快，不值得引入任务队列

已有的策略见 `PRESETS`。
"""

from __future__ import annotations

import os
import random
from typing import Any

import numpy as np
import pandas as pd
import sqlite3

KDATA = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")


# --------------------------------------------------------------------- presets
PRESETS: dict[str, dict[str, Any]] = {
    "reversal": {
        "label": "横截面反转",
        "desc": "每隔 N 日，按过去 M 日跌幅排序，买入跌得最多的 P% 股票，持有 N 日等权。",
        "params": {"lookback": 20, "hold": 5, "top_pct": 10, "start": "2025-01-02", "end": "2026-12-04"},
    },
    "momentum": {
        "label": "横截面动量",
        "desc": "每隔 N 日，买入过去 M 日涨幅最大的 P% 股票，持有 N 日等权。",
        "params": {"lookback": 60, "hold": 5, "top_pct": 10, "start": "2025-01-02", "end": "2026-12-04"},
    },
    "lowvol": {
        "label": "低波动",
        "desc": "每隔 N 日，买入过去 M 日日收益波动率最低的 P% 股票，持有 N 日等权。",
        "params": {"lookback": 60, "hold": 5, "top_pct": 10, "start": "2025-01-02", "end": "2026-12-04"},
    },
}


def load_prices(start: str, end: str) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """返回 (开盘价宽表, 收盘价宽表, 交易日列表)，均为 日期 × 标的。"""
    conn = sqlite3.connect(f"file:{KDATA}?mode=ro", uri=True)
    try:
        df = pd.read_sql_query(
            "SELECT substr(timestamp,1,10) AS d, entity_id, open, close "
            "FROM stock_1d_hfq_kdata WHERE substr(timestamp,1,10) BETWEEN ? AND ?",
            conn, params=(start, end))
    finally:
        conn.close()
    o = df.pivot_table(index="d", columns="entity_id", values="open", aggfunc="last").sort_index()
    c = df.pivot_table(index="d", columns="entity_id", values="close", aggfunc="last").sort_index()
    # 剔除覆盖不足的标的，避免停牌股干扰排序
    ok = c.notna().sum() >= len(c) * 0.7
    return o.loc[:, ok], c.loc[:, ok], list(c.index)


def _score(kind: str, c: pd.DataFrame, lookback: int) -> pd.DataFrame:
    if kind == "reversal":
        return -(c / c.shift(lookback) - 1)          # 跌得越多分越高
    if kind == "momentum":
        return c / c.shift(lookback) - 1             # 涨得越多分越高
    if kind == "lowvol":
        return -c.pct_change().rolling(lookback).std()  # 波动越低分越高
    raise ValueError(f"未知策略: {kind}")


def _run_periods(score: pd.DataFrame, o: pd.DataFrame, c: pd.DataFrame,
                 dates: list[str], hold: int, top_pct: float,
                 n_pick: int | None = None, seed: int | None = None) -> list[float]:
    """按 hold 日为一个周期，每期取分数最高的 top_pct 等权持有。返回每期收益。"""
    rng = random.Random(seed) if seed is not None else None
    rets: list[float] = []
    i = 0
    while i + hold < len(dates):
        d_sig = dates[i]
        d_entry = dates[i + 1]
        d_exit = dates[i + hold]
        if d_sig not in score.index:
            i += 1
            continue
        row = score.loc[d_sig].dropna()
        if len(row) < 20:
            i += 1
            continue
        k = n_pick or max(1, int(len(row) * top_pct / 100))
        if rng is not None:
            picks = rng.sample(list(row.index), min(k, len(row)))
        else:
            picks = list(row.nlargest(k).index)

        entry = o.loc[d_entry, picks] if d_entry in o.index else None
        exit_ = c.loc[d_exit, picks] if d_exit in c.index else None
        if entry is None or exit_ is None:
            i += hold
            continue
        ok = entry.notna() & exit_.notna() & (entry > 0)
        if ok.sum() == 0:
            i += hold
            continue
        r = float((exit_[ok] / entry[ok] - 1).mean())
        rets.append(r)
        i += hold
    return rets


def _metrics(rets: list[float]) -> dict[str, Any]:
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
        "best": float(r.max() * 100),
        "worst": float(r.min() * 100),
    }


def run(kind: str, params: dict[str, Any], permutations: int = 50) -> dict[str, Any]:
    """执行一次回测，返回策略指标 + 随机对照分布。"""
    if kind not in PRESETS:
        raise ValueError(f"未知策略: {kind}")
    p = {**PRESETS[kind]["params"], **(params or {})}
    lookback, hold = int(p["lookback"]), int(p["hold"])
    top_pct = float(p["top_pct"])

    o, c, dates = load_prices(p["start"], p["end"])
    score = _score(kind, c, lookback)
    rets = _run_periods(score, o, c, dates, hold, top_pct)
    base = _metrics(rets)

    totals, means, wins = [], [], []
    for s in range(permutations):
        rr = _run_periods(score, o, c, dates, hold, top_pct, seed=1000 + s)
        m = _metrics(rr)
        if m.get("periods"):
            totals.append(m["total"]); means.append(m["avg"]); wins.append(m["win_rate"])

    pct = None
    rand_mean = None
    if totals:
        t = np.array(totals)
        rand_mean = float(t.mean())
        pct = float((t < base["total"]).mean() * 100)

    return {
        "kind": kind,
        "label": PRESETS[kind]["label"],
        "params": p,
        "metrics": base,
        "random": {"mean_total": rand_mean, "percentile": pct,
                   "mean_avg": float(np.mean(means)) if means else None,
                   "mean_win": float(np.mean(wins)) if wins else None,
                   "p5": float(np.percentile(totals, 5)) if totals else None,
                   "p95": float(np.percentile(totals, 95)) if totals else None},
        "universe": int(c.shape[1]),
        "trading_days": len(dates),
    }
