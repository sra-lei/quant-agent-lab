"""策略执行与登记。

把散落在脚本里的回测统一到这里，供「策略」页一键运行并留档。

当前登记的策略
--------------
* `er_mai`      日线二买（每日按力度取 TopN）
* `zhongshu`    中枢突破（事件型）
* `reversal`    横截面反转
* `momentum`    横截面动量
* `lowvol`      低波动

统一返回结构：
    {"metrics": {...}, "random": {...}, "extra": {...}}
其中 metrics 恒含 periods / win_rate / avg（每期均值），累计与回撤只在
周期不重叠时才有意义，这里不作为主指标。
"""

from __future__ import annotations

import os
import random
import sqlite3
from typing import Any

import numpy as np
import pandas as pd

from app.strategy import engine, zhongshu

SIGNAL_DB = os.path.expanduser("~/zvt-home/trade_signals.db")
KDATA = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")

PRESETS: dict[str, dict[str, Any]] = {
    "er_mai": {
        "label": "日线二买",
        "desc": "每日按分型力度取前 N 只，次日开盘买入，持有 N 日等权。",
        "params": {"topn": 5, "hold": 5, "start": "2026-07-01", "end": "2026-12-04"},
    },
    "zhongshu": {
        "label": "中枢突破",
        "desc": "价格首次站上缠论中枢上沿（中枢成型≥10 日、突破幅度≤5%），持有 N 日等权。",
        "params": {"hold": 10, "max_break_pct": 0.05, "start": "2025-01-02", "end": "2026-12-04"},
    },
    "reversal": {**engine.PRESETS["reversal"], "params": dict(engine.PRESETS["reversal"]["params"])},
    "momentum": {**engine.PRESETS["momentum"], "params": dict(engine.PRESETS["momentum"]["params"])},
    "lowvol": {**engine.PRESETS["lowvol"], "params": dict(engine.PRESETS["lowvol"]["params"])},
}


def _er_mai(params: dict[str, Any], permutations: int) -> dict[str, Any]:
    topn, hold = int(params["topn"]), int(params["hold"])
    conn = sqlite3.connect(f"file:{KDATA}?mode=ro", uri=True)
    df = pd.read_sql_query(
        "SELECT substr(timestamp,1,10) d, entity_id, open, close FROM stock_1d_hfq_kdata "
        "WHERE substr(timestamp,1,10) BETWEEN ? AND ?",
        conn, params=(params["start"], params["end"]))
    conn.close()
    o = df.pivot_table(index="d", columns="entity_id", values="open", aggfunc="last").sort_index()
    c = df.pivot_table(index="d", columns="entity_id", values="close", aggfunc="last").sort_index()
    dates = list(o.index)

    s = sqlite3.connect(f"file:{SIGNAL_DB}?mode=ro", uri=True)
    sig = pd.read_sql_query(
        "SELECT trade_date, stock_code, strength FROM daily_signals "
        "WHERE trade_date BETWEEN ? AND ? ORDER BY trade_date, strength DESC",
        s, params=(params["start"], params["end"]))
    s.close()
    sig["eid"] = sig["stock_code"].map(lambda x: ("stock_sh_" if x.startswith("6") else "stock_sz_") + x)
    pos = {d: i for i, d in enumerate(dates)}

    def cohort(day: str, picks: list[str]) -> float | None:
        i = pos.get(day, -1)
        if i < 0 or i + 1 + hold - 1 >= len(dates):
            return None
        p0 = o.loc[dates[i + 1], [p for p in picks if p in o.columns]]
        p1 = c.loc[dates[i + hold], [p for p in picks if p in o.columns]]
        ok = p0.notna() & p1.notna() & (p0 > 0)
        return float((p1[ok] / p0[ok] - 1).mean()) if ok.sum() else None

    picks_by_day = {d: list(g.nlargest(topn, "strength").eid) for d, g in sig.groupby("trade_date")}
    rets = [r for d, p in picks_by_day.items() if (r := cohort(d, p)) is not None]

    universe = [e for e in o.columns if c[e].notna().sum() > len(dates) * 0.7]
    rng = random.Random(20261205)
    totals, means = [], []
    for _ in range(permutations):
        rr = []
        for d, p in picks_by_day.items():
            sample = rng.sample(universe, len(p))
            r = cohort(d, sample)
            if r is not None:
                rr.append(r)
        if rr:
            arr = np.array(rr)
            means.append(float(arr.mean() * 100))
            totals.append(float((np.cumprod(1 + arr)[-1] - 1) * 100))

    m = _metrics(rets)
    return {
        "metrics": m,
        "random": {
            "mean_avg": float(np.mean(means)) if means else None,
            "mean_total": float(np.mean(totals)) if totals else None,
            "percentile": float(np.mean(np.array(totals) < m.get("total", 0)) * 100) if totals else None,
        },
        "extra": {"signals": int(len(sig)), "signal_days": int(sig["trade_date"].nunique())},
    }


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


def run(kind: str, params: dict[str, Any] | None = None, permutations: int = 20) -> dict[str, Any]:
    if kind not in PRESETS:
        raise ValueError(f"未知策略: {kind}")
    p = {**PRESETS[kind]["params"], **(params or {})}

    if kind == "er_mai":
        out = _er_mai(p, permutations)
    elif kind == "zhongshu":
        r = zhongshu.run(start=p["start"], end=p["end"], hold=int(p["hold"]),
                         max_break_pct=float(p["max_break_pct"]), permutations=permutations)
        out = {"metrics": r.get("metrics", {}), "random": r.get("random", {}),
               "extra": {"signals": r.get("signals"), "signal_days": r.get("signal_days")}}
    else:
        r = engine.run(kind, p, permutations=permutations)
        out = {"metrics": r.get("metrics", {}), "random": r.get("random", {}),
               "extra": {"universe": r.get("universe"), "trading_days": r.get("trading_days")}}

    out["kind"] = kind
    out["label"] = PRESETS[kind]["label"]
    out["params"] = p
    return out
