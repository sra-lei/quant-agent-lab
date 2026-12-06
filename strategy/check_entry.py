"""入场端检验：信号发出后，买入是否已经晚了？

对每个信号：T+1 开盘买入，看
  r1/r3   买入后第 1、3 个交易日收盘相对入场价的收益
  mae3    前 3 日最大不利偏移（最低价 / 入场价 - 1）
  mfe3    前 3 日最大有利偏移（最高价 / 入场价 - 1）
并与同日随机选股对照，判断信号在入场时点是否还有信息。
"""

from __future__ import annotations

import os
import random
import sqlite3

import numpy as np
import pandas as pd

HOME = os.path.expanduser("~")
K = f"{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db"
S = f"{HOME}/zvt-home/trade_signals.db"
START, END = "2026-07-01", "2026-12-04"


def main():
    conn = sqlite3.connect(f"file:{K}?mode=ro", uri=True)
    df = pd.read_sql_query(
        "SELECT substr(timestamp,1,10) d, entity_id, open, high, low, close "
        "FROM stock_1d_hfq_kdata WHERE substr(timestamp,1,10) >= '2026-06-01' ORDER BY timestamp", conn)
    conn.close()
    o = df.pivot_table(index="d", columns="entity_id", values="open", aggfunc="last").sort_index()
    h = df.pivot_table(index="d", columns="entity_id", values="high", aggfunc="last").sort_index()
    lo = df.pivot_table(index="d", columns="entity_id", values="low", aggfunc="last").sort_index()
    c = df.pivot_table(index="d", columns="entity_id", values="close", aggfunc="last").sort_index()
    dates = list(o.index)

    s = sqlite3.connect(f"file:{S}?mode=ro", uri=True)
    sig = pd.read_sql_query(
        "SELECT trade_date, stock_code, strength FROM daily_signals WHERE trade_date BETWEEN ? AND ?",
        s, params=[START, END])
    s.close()
    sig["eid"] = sig["stock_code"].map(lambda x: ("stock_sh_" if x.startswith("6") else "stock_sz_") + x)

    def measure(eid, i):
        """i = 信号日在 dates 中的位置。"""
        if i + 4 >= len(dates) or eid not in o.columns:
            return None
        e = dates[i + 1]
        entry = o.loc[e, eid]
        if not np.isfinite(entry) or entry <= 0:
            return None
        d1 = dates[i + 2]
        d3 = dates[i + 4]
        r1 = c.loc[d1, eid] / entry - 1
        r3 = c.loc[d3, eid] / entry - 1
        sub_hi = h.loc[e:d3, eid].max()
        sub_lo = lo.loc[e:d3, eid].min()
        return (r1 * 100, r3 * 100, (sub_hi / entry - 1) * 100, (sub_lo / entry - 1) * 100)

    rows = []
    for _, r in sig.iterrows():
        if r["trade_date"] not in o.index:
            continue
        m = measure(r["eid"], dates.index(r["trade_date"]))
        if m:
            rows.append((r["trade_date"], r["eid"], r["strength"], *m))
    T = pd.DataFrame(rows, columns=["d", "eid", "strength", "r1", "r3", "mfe3", "mae3"])

    print(f"样本 {len(T)} 笔 | 区间 {START} ~ {END}\n")
    print("=== 买入后表现（相对入场价）===")
    print(f"  首日收盘    均值 {T.r1.mean():+.2f}% | 中位 {T.r1.median():+.2f}% | 收正比例 {(T.r1 > 0).mean()*100:.1f}%")
    print(f"  第3日收盘   均值 {T.r3.mean():+.2f}% | 中位 {T.r3.median():+.2f}% | 收正比例 {(T.r3 > 0).mean()*100:.1f}%")
    print(f"  3日最大浮盈 均值 {T.mfe3.mean():+.2f}% | 中位 {T.mfe3.median():+.2f}%")
    print(f"  3日最大浮亏 均值 {T.mae3.mean():+.2f}% | 中位 {T.mae3.median():+.2f}%")
    print(f"  ★ 买入即亏（首日收阴）: {(T.r1 < 0).mean()*100:.1f}% | 首日跌破 -2%: {(T.r1 <= -2).mean()*100:.1f}%")

    # 随机对照
    universe = [e for e in o.columns if c[e].notna().sum() > 60]
    rng = random.Random(20261205)
    ctrl = []
    for d in sorted(T.d.unique()):
        i = dates.index(d)
        if i + 4 >= len(dates):
            continue
        for _ in range(20):
            eid = rng.choice(universe)
            m = measure(eid, i)
            if m:
                ctrl.append(m)
    C = pd.DataFrame(ctrl, columns=["r1", "r3", "mfe3", "mae3"])
    print("\n=== 同日随机选股对照 ===")
    print(f"  首日收盘    均值 {C.r1.mean():+.2f}% | 收正比例 {(C.r1 > 0).mean()*100:.1f}%")
    print(f"  第3日收盘   均值 {C.r3.mean():+.2f}% | 收正比例 {(C.r3 > 0).mean()*100:.1f}%")
    print(f"  3日最大浮盈 均值 {C.mfe3.mean():+.2f}% | 3日最大浮亏 均值 {C.mae3.mean():+.2f}%")
    print(f"\n  ★ 信号 vs 随机 首日均值差: {T.r1.mean() - C.r1.mean():+.2f}pp")

    print("\n=== 按力度分档（首日 / 第3日）===")
    T["tier"] = pd.cut(T.strength, [0, 0.05, 0.10, 9], labels=["<0.05", "0.05~0.10", "≥0.10"])
    for t, g in T.groupby("tier", observed=True):
        print(f"  {t:9s} | {len(g):4d} 笔 | 首日 {g.r1.mean():+6.2f}% | 第3日 {g.r3.mean():+6.2f}% | 浮盈 {g.mfe3.mean():+5.2f}% | 浮亏 {g.mae3.mean():+5.2f}%")


if __name__ == "__main__":
    main()
