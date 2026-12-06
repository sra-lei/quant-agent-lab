"""交易口径回测：按实际用法评估日线二买。

与复盘页的差别
--------------
* 复盘页：整池等权、固定持有 5 天、无止盈止损 → 测的是"选股器"
* 本脚本：每日 TopN、T+1 开盘买入、止损、最长持有 10 天 → 测的是"交易策略"

规则
----
* 信号在收盘后产生 → 次日开盘买入（T+1 open）
* 止损 = 分型日往前 5 根 K 线的最低价 × 0.98（与线上 suggested_stop 同口径）
* 持有上限 10 个交易日，到期按收盘卖出
* 触发止损当日按 min(开盘价, 止损价) 成交（跳空则按开盘）

资金模型（重要）
----------------
固定仓位法：每个仓位占用 `权益 / 最大同时持仓数`，最大同时持仓 = TopN × 持有天数。
这样不会出现"每天满仓、持仓重叠 10 天"的隐性杠杆——那是第一版的错误，
会把收益放大十倍，累计 -50% 其实只是每天 -2% 乘以 30 天的假象。
"""

from __future__ import annotations

import os
import random
import sqlite3
from collections import defaultdict

import numpy as np
import pandas as pd

HOME = os.path.expanduser("~")
KDATA = f"{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db"
SIGNAL = f"{HOME}/zvt-home/trade_signals.db"

START = os.environ.get("BT_START", "2026-07-01")
END = os.environ.get("BT_END", "2026-12-31")
TOPN = int(os.environ.get("BT_TOPN", "5"))
HOLD = int(os.environ.get("BT_HOLD", "10"))
STOP_PCT = float(os.environ.get("BT_STOP_PCT", "0.02"))
FIXED_STOP = os.environ.get("BT_FIXED_STOP", "")
PERM = int(os.environ.get("BT_PERM", "200"))
SLOTS = TOPN * HOLD
SIGNAL_TYPES = ("日线二买", "底分型")


def load_data():
    conn = sqlite3.connect(f"file:{KDATA}?mode=ro", uri=True)
    kstart = os.environ.get("BT_KSTART", "2026-05-01")
    df = pd.read_sql_query(
        "SELECT substr(timestamp,1,10) AS d, entity_id, open, high, low, close "
        "FROM stock_1d_hfq_kdata WHERE substr(timestamp,1,10) >= ? ORDER BY timestamp",
        conn, params=[kstart],
    )
    conn.close()
    pv = {k: df.pivot_table(index="d", columns="entity_id", values=v, aggfunc="last").sort_index()
          for k, v in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"))}
    return pv["o"], pv["h"], pv["l"], pv["c"]


def code_to_eid(code: str) -> str:
    return ("stock_sh_" if code.startswith("6") else "stock_sz_") + code


def load_signals() -> pd.DataFrame:
    csv = os.environ.get("BT_SIGNAL_CSV", "")
    if csv:
        df = pd.read_csv(csv)
        if "eid" not in df.columns:
            df["eid"] = df["stock_code"].astype(str).str.zfill(6).map(code_to_eid)
        return df
    conn = sqlite3.connect(f"file:{SIGNAL}?mode=ro", uri=True)
    marks = ",".join("?" * len(SIGNAL_TYPES))
    df = pd.read_sql_query(
        f"SELECT trade_date, stock_code, strength, signal_date FROM daily_signals "
        f"WHERE trade_date >= ? AND trade_date <= ? AND signal_type IN ({marks}) "
        f"ORDER BY trade_date, strength DESC",
        conn, params=[START, END, *SIGNAL_TYPES],
    )
    conn.close()
    df["eid"] = df["stock_code"].map(code_to_eid)
    return df


def fractal_low(low: pd.DataFrame, eid: str, signal_day: str, back: int = 5):
    """分型日（不是信号生成日）往前 5 根 K 线的最低价。"""
    if eid not in low.columns or signal_day not in low.index:
        return None
    idx = low.index.get_loc(signal_day)
    win = low.iloc[max(0, idx - back + 1): idx + 1][eid].dropna()
    return float(win.min()) if len(win) else None


def simulate(dates, o, low, c, picks_by_day, fixed_stop=None, slots=SLOTS, hold=HOLD):
    """固定仓位组合模拟。picks_by_day[date] = [(eid, stop_price), ...]，次日开盘买入。"""
    cash = 1.0
    positions = []
    equity_curve = []
    trades = []
    frac = 1.0 / slots

    for i, d in enumerate(dates):
        # ---- 1. 先处理卖出（用当天的最低价判断止损）
        keep = []
        for p in positions:
            p["days"] += 1
            eid = p["eid"]
            lo = low.loc[d, eid] if (d in low.index and eid in low.columns) else np.nan
            exit_px, why = None, None
            if np.isfinite(lo) and lo <= p["stop"]:
                op = o.loc[d, eid] if d in o.index else np.nan
                exit_px = min(op, p["stop"]) if np.isfinite(op) else p["stop"]
                why = "stop"
            elif p["days"] >= hold:
                exit_px = c.loc[d, eid] if d in c.index else np.nan
                why = "timeout"
            if exit_px is not None and np.isfinite(exit_px):
                cash += p["shares"] * exit_px
                trades.append({"date": p["open_date"], "eid": eid, "ret": exit_px / p["entry"] - 1,
                               "days": p["days"], "why": why})
            else:
                keep.append(p)
        positions = keep

        # ---- 2. 再处理买入（昨天收盘产生的信号，今天开盘买）
        if i > 0:
            sig_day = dates[i - 1]
            picks = picks_by_day.get(sig_day, [])
            if picks:
                equity = cash + sum(p["shares"] * (c.loc[d, p["eid"]] if np.isfinite(c.loc[d, p["eid"]]) else p["entry"])
                                    for p in positions)
                for eid, stop in picks:
                    if len(positions) >= slots:
                        break
                    if eid not in o.columns or d not in o.index:
                        continue
                    entry = o.loc[d, eid]
                    if not np.isfinite(entry) or entry <= 0:
                        continue
                    stop_px = entry * (1 - fixed_stop) if fixed_stop else stop
                    if stop_px is None or stop_px >= entry:
                        stop_px = entry * 0.92
                    budget = min(equity * frac, cash)
                    if budget <= 0:
                        continue
                    shares = budget / entry
                    cash -= shares * entry
                    positions.append({"eid": eid, "entry": entry, "stop": stop_px,
                                      "shares": shares, "days": 0, "open_date": d})

        # ---- 3. 收盘估值
        mv = 0.0
        for p in positions:
            px = c.loc[d, p["eid"]] if (d in c.index and p["eid"] in c.columns) else np.nan
            mv += p["shares"] * (px if np.isfinite(px) else p["entry"])
        equity_curve.append(cash + mv)

    # 未平仓按最后收盘估值计入
    for p in positions:
        px = c.iloc[-1][p["eid"]] if p["eid"] in c.columns else p["entry"]
        trades.append({"date": p["open_date"], "eid": p["eid"],
                       "ret": (px if np.isfinite(px) else p["entry"]) / p["entry"] - 1,
                       "days": p["days"], "why": "open"})
    return trades, equity_curve


def stats(trades, equity):
    if not trades:
        return {}
    r = np.array([t["ret"] for t in trades])
    wins, losses = r[r > 0], r[r <= 0]
    eq = np.array(equity)
    peak = np.maximum.accumulate(eq)
    return {
        "n": len(trades),
        "win": float((r > 0).mean()),
        "avg": float(r.mean()),
        "payoff": abs(float(wins.mean() / losses.mean())) if len(wins) and len(losses) else 0.0,
        "stop_rate": float(np.mean([t["why"] == "stop" for t in trades])),
        "avg_days": float(np.mean([t["days"] for t in trades])),
        "total": float(eq[-1] - 1),
        "mdd": float(((eq - peak) / peak).min()),
    }


def show(name, s):
    if not s:
        print(f"{name}: 无成交")
        return
    print(f"{name:14s} | {s['n']:4d} 笔 | 胜率 {s['win']*100:5.1f}% | 均值 {s['avg']*100:+6.2f}% | "
          f"盈亏比 {s['payoff']:4.2f} | 止损率 {s['stop_rate']*100:4.1f}% | 持仓 {s['avg_days']:4.1f}d | "
          f"累计 {s['total']*100:+7.1f}% | 回撤 {s['mdd']*100:6.1f}%")


def build_picks(sig, low, stop_pct, topn):
    picks = {}
    for d, grp in sig.groupby("trade_date"):
        top = grp.nlargest(topn, "strength")
        items = []
        for _, row in top.iterrows():
            sd = row["signal_date"] if isinstance(row["signal_date"], str) and row["signal_date"] else d
            fl = fractal_low(low, row["eid"], sd)
            items.append((row["eid"], fl * (1 - stop_pct) if fl is not None else None))
        picks[d] = items
    return picks


def main():
    o, _h, low, c = load_data()
    sig = load_signals()
    dates = [d for d in o.index if START <= d <= END]
    fixed = float(FIXED_STOP) if FIXED_STOP else None
    stop_label = f"固定 {fixed*100:.0f}%" if fixed else "分型低点×0.98"
    print(f"区间 {dates[0]} ~ {dates[-1]}（{len(dates)} 交易日）| TopN={TOPN} 持有≤{HOLD}日 | 止损={stop_label} "
          f"| 最大同时持仓 {SLOTS} 个仓位\n")

    picks = build_picks(sig, low, STOP_PCT, TOPN)
    trades, eq = simulate(dates, o, low, c, picks, fixed_stop=fixed)
    base = stats(trades, eq)
    show("策略 TopN", base)
    utilization = float(np.mean([min(1.0, x) for x in []]) if False else 0)
    print(f"{'':14s} | 信号日 {len(picks)} 个 | 期末权益 {1+base['total']:.3f}\n")

    # ---- 随机对照
    universe = [e for e in o.columns if c[e].notna().sum() > len(dates) * 0.8]
    rng = random.Random(20261203)
    totals, means, wins = [], [], []
    for _ in range(PERM):
        rp = {}
        for d in picks:
            sample = rng.sample(universe, min(TOPN, len(universe)))
            items = []
            for eid in sample:
                fl = fractal_low(low, eid, d)
                items.append((eid, fl * (1 - STOP_PCT) if fl is not None else None))
            rp[d] = items
        t2, e2 = simulate(dates, o, low, c, rp, fixed_stop=fixed)
        s2 = stats(t2, e2)
        if s2:
            totals.append(s2["total"]); means.append(s2["avg"]); wins.append(s2["win"])
    if totals:
        t, m = np.array(totals), np.array(means)
        print(f"{'随机对照均值':14s} | 累计 {t.mean()*100:+7.1f}% | 中位 {np.median(t)*100:+7.1f}% | "
              f"5%分位 {np.percentile(t,5)*100:+7.1f}% | 95%分位 {np.percentile(t,95)*100:+7.1f}% | 单笔均值 {m.mean()*100:+.2f}%")
        print(f"{'':14s} | 策略累计 {base['total']*100:+.1f}% → 随机分布第 {(t < base['total']).mean()*100:.0f} 百分位")
        print(f"{'':14s} | 单笔均值：策略 {base['avg']*100:+.2f}% vs 随机 {m.mean()*100:+.2f}%\n")

    # ---- 力度档拆分
    for label, cond in [("强档≥0.10", lambda x: x >= 0.10),
                        ("0.05~0.10", lambda x: (x >= 0.05) & (x < 0.10)),
                        ("<0.05", lambda x: x < 0.05)]:
        sub = sig[sig["strength"].map(cond)]
        if sub.empty:
            continue
        pk = build_picks(sub, low, STOP_PCT, TOPN)
        t3, e3 = simulate(dates, o, low, c, pk, fixed_stop=fixed)
        show(label, stats(t3, e3))


if __name__ == "__main__":
    main()
