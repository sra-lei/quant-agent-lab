"""出场参数扫描：止损方式 × 持有期 × 止盈/移动止盈。

复用 backtest_trade 的选股与资金模型：
- 每日按力度取 Top5，T+1 开盘买入
- 固定仓位法（每仓 = 权益 / 最大同时持仓数）
- 出场顺序：止损 → 固定止盈 → 移动止盈 → 到期

输出：按单笔均值排序的表格。
"""

from __future__ import annotations

import itertools
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

HOME = os.path.expanduser("~")
KDATA = f"{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db"
SIGNAL = f"{HOME}/zvt-home/trade_signals.db"

START = os.environ.get("SW_START", "2026-07-01")
END = os.environ.get("SW_END", "2026-12-04")
TOPN = int(os.environ.get("SW_TOPN", "5"))

STOP_MODES = [
    ("分型低点×0.98", "fractal", 0.98),
    ("固定 6%", "fixed", 0.06),
    ("固定 8%", "fixed", 0.08),
    ("固定 10%", "fixed", 0.10),
    ("不止损", "none", None),
]
HOLDS = [3, 5, 10, 15]
EXITS = [
    ("无", None, None),
    ("止盈+10%", "tp", 0.10),
    ("移动止盈 8%", "trail", 0.08),
    ("移动止盈 12%", "trail", 0.12),
]


def load():
    conn = sqlite3.connect(f"file:{KDATA}?mode=ro", uri=True)
    df = pd.read_sql_query(
        "SELECT substr(timestamp,1,10) AS d, entity_id, open, high, low, close "
        "FROM stock_1d_hfq_kdata WHERE substr(timestamp,1,10) >= '2026-05-01' ORDER BY timestamp",
        conn)
    conn.close()
    pv = {k: df.pivot_table(index="d", columns="entity_id", values=v, aggfunc="last").sort_index()
          for k, v in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"))}
    s = sqlite3.connect(f"file:{SIGNAL}?mode=ro", uri=True)
    sig = pd.read_sql_query(
        "SELECT trade_date, stock_code, strength, signal_date FROM daily_signals "
        "WHERE trade_date BETWEEN ? AND ? ORDER BY trade_date, strength DESC",
        s, params=[START, END])
    s.close()
    sig["eid"] = sig["stock_code"].map(lambda c: ("stock_sh_" if c.startswith("6") else "stock_sz_") + c)
    return pv["o"], pv["h"], pv["l"], pv["c"], sig


def fractal_low(low, eid, day, back=5):
    if eid not in low.columns or day not in low.index:
        return None
    i = low.index.get_loc(day)
    w = low.iloc[max(0, i - back + 1): i + 1][eid].dropna()
    return float(w.min()) if len(w) else None


def simulate(dates, o, h, low, c, picks_by_day, stop_kind, stop_val, hold, exit_kind, exit_val):
    slots = TOPN * hold
    frac = 1.0 / slots
    cash = 1.0
    positions = []
    equity = []
    trades = []

    for i, d in enumerate(dates):
        keep = []
        for p in positions:
            eid = p["eid"]
            p["days"] += 1
            lo = low.loc[d, eid] if (d in low.index and eid in low.columns) else np.nan
            hi = h.loc[d, eid] if (d in h.index and eid in h.columns) else np.nan
            op = o.loc[d, eid] if d in o.index else np.nan
            px, why = None, None

            # 1) 止损
            if p["stop"] is not None and np.isfinite(lo) and lo <= p["stop"]:
                px = min(op, p["stop"]) if np.isfinite(op) else p["stop"]
                why = "stop"
            # 2) 固定止盈
            elif p["tp"] is not None and np.isfinite(hi) and hi >= p["tp"]:
                px = max(op, p["tp"]) if np.isfinite(op) else p["tp"]
                why = "tp"
            # 3) 移动止盈（从持仓期最高点回撤）
            elif p["trail"] is not None and p["peak"] is not None:
                trigger = p["peak"] * (1 - p["trail"])
                if np.isfinite(lo) and lo <= trigger:
                    px = min(op, trigger) if np.isfinite(op) else trigger
                    why = "trail"
            # 4) 到期
            if px is None and p["days"] >= hold:
                px = c.loc[d, eid] if d in c.index else np.nan
                why = "timeout"
            if px is not None and np.isfinite(px):
                cash += p["shares"] * px
                trades.append({"ret": px / p["entry"] - 1, "days": p["days"], "why": why})
            else:
                if np.isfinite(hi):
                    p["peak"] = hi if p["peak"] is None else max(p["peak"], hi)
                keep.append(p)
        positions = keep

        if i > 0:
            for eid, fstop in picks_by_day.get(dates[i - 1], []):
                if len(positions) >= slots or eid not in o.columns or d not in o.index:
                    continue
                entry = o.loc[d, eid]
                if not np.isfinite(entry) or entry <= 0:
                    continue
                if stop_kind == "fractal":
                    st = fstop
                    if st is None or st >= entry:
                        st = entry * 0.92
                elif stop_kind == "fixed":
                    st = entry * (1 - stop_val)
                else:
                    st = None
                eq = cash + sum(q["shares"] * (c.loc[d, q["eid"]] if np.isfinite(c.loc[d, q["eid"]]) else q["entry"])
                                for q in positions)
                budget = min(eq * frac, cash)
                if budget <= 0:
                    continue
                shares = budget / entry
                cash -= shares * entry
                positions.append({"eid": eid, "entry": entry, "shares": shares, "days": 0,
                                  "stop": st, "peak": None,
                                  "tp": entry * (1 + exit_val) if exit_kind == "tp" else None,
                                  "trail": exit_val if exit_kind == "trail" else None})

        mv = 0.0
        for p in positions:
            x = c.loc[d, p["eid"]] if (d in c.index and p["eid"] in c.columns) else np.nan
            mv += p["shares"] * (x if np.isfinite(x) else p["entry"])
        equity.append(cash + mv)

    for p in positions:  # 未平仓按最后收盘估值
        x = c.iloc[-1][p["eid"]] if p["eid"] in c.columns else p["entry"]
        trades.append({"ret": (x if np.isfinite(x) else p["entry"]) / p["entry"] - 1,
                       "days": p["days"], "why": "open"})
    return trades, equity


def metrics(trades, equity):
    r = np.array([t["ret"] for t in trades])
    if not len(r):
        return None
    w, l = r[r > 0], r[r <= 0]
    eq = np.array(equity)
    peak = np.maximum.accumulate(eq)
    return {
        "n": len(r), "win": (r > 0).mean() * 100, "avg": r.mean() * 100,
        "payoff": abs(w.mean() / l.mean()) if len(w) and len(l) else 0,
        "stop_rate": np.mean([t["why"] == "stop" for t in trades]) * 100,
        "days": np.mean([t["days"] for t in trades]),
        "total": (eq[-1] - 1) * 100, "mdd": ((eq - peak) / peak).min() * 100,
    }


def main():
    o, h, low, c, sig = load()
    dates = [d for d in o.index if START <= d <= END]
    picks = {}
    for d, g in sig.groupby("trade_date"):
        items = []
        for _, row in g.nlargest(TOPN, "strength").iterrows():
            sd = row["signal_date"] if isinstance(row["signal_date"], str) and row["signal_date"] else d
            fl = fractal_low(low, row["eid"], sd)
            items.append((row["eid"], fl * 0.98 if fl else None))
        picks[d] = items

    rows = []
    for (sl, sk, sv), hold, (el, ek, ev) in itertools.product(STOP_MODES, HOLDS, EXITS):
        t, e = simulate(dates, o, h, low, c, picks, sk, sv, hold, ek, ev)
        m = metrics(t, e)
        if m:
            rows.append({"止损": sl, "持有": hold, "止盈": el, **m})

    df = pd.DataFrame(rows).sort_values("avg", ascending=False)
    print(f"区间 {dates[0]} ~ {dates[-1]}（{len(dates)} 交易日）| TopN={TOPN} | 共 {len(df)} 组参数\n")
    print(f"{'止损':<14}{'持有':>4}{'止盈':<14}{'笔数':>6}{'胜率':>7}{'均值':>8}{'盈亏比':>7}{'止损率':>7}{'累计':>9}{'回撤':>8}")
    for _, r in df.head(15).iterrows():
        print(f"{r['止损']:<14}{int(r['持有']):>4}{r['止盈']:<14}{int(r['n']):>6}{r['win']:>6.1f}%{r['avg']:>+8.2f}"
              f"{r['payoff']:>7.2f}{r['stop_rate']:>6.1f}%{r['total']:>+9.1f}%{r['mdd']:>7.1f}%")
    print("\n--- 最差 5 组 ---")
    for _, r in df.tail(5).iterrows():
        print(f"{r['止损']:<14}{int(r['持有']):>4}{r['止盈']:<14}{int(r['n']):>6}{r['win']:>6.1f}%{r['avg']:>+8.2f}"
              f"{r['payoff']:>7.2f}{r['stop_rate']:>6.1f}%{r['total']:>+9.1f}%{r['mdd']:>7.1f}%")
    df.to_csv(f"{HOME}/zvt-home/logs/sweep_exit.csv", index=False)
    print(f"\n完整结果已存 logs/sweep_exit.csv（{len(df)} 行）")


if __name__ == "__main__":
    main()
