"""持仓/交割单数据的统一分析口径。

用途：每次做交易分析都用同一个脚本，保证结论可比。
    python strategy/analyze_positions.py            # 文本报告
    python strategy/analyze_positions.py --json     # 机器可读，便于和历史基线对比

口径说明
--------
* 只统计 `positions.status='closed'` 的仓位（已实现盈亏），当前持仓的浮盈不进入统计
* 收益率 = realized_pnl / 累计买入成本（含手续费）
* 持有天数 = close_date - open_date（自然日，不是交易日）
* 盈亏比 = 平均盈利 / |平均亏损|；保本胜率 = 1 / (1 + 盈亏比)
* 费用来自 position_trades.fee（交割单导入时已把佣金/印花税/过户费合并）
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import statistics as st
from collections import defaultdict
from datetime import date
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "backend" / "quant_agent_lab.db"


def _days(a: str, b: str) -> int:
    y1, m1, d1 = map(int, a.split("-"))
    y2, m2, d2 = map(int, b.split("-"))
    return (date(y2, m2, d2) - date(y1, m1, d1)).days


def analyze(db_path: Path = DB) -> dict:
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    positions = {p["position_id"]: p for p in db.execute("select * from positions")}
    trades = db.execute("select * from position_trades").fetchall()

    cost: dict[str, float] = defaultdict(float)
    buy_n: dict[str, int] = defaultdict(int)
    for t in trades:
        if t["side"] == "buy":
            cost[t["position_id"]] += t["price"] * t["quantity"] + (t["fee"] or 0)
            buy_n[t["position_id"]] += 1

    rows = []
    for pid, p in positions.items():
        if p["status"] != "closed" or cost[pid] <= 0:
            continue
        rows.append(
            {
                "code": p["stock_code"],
                "name": p["stock_name"],
                "open": p["open_date"],
                "close": p["close_date"],
                "pnl": p["realized_pnl"],
                "cost": cost[pid],
                "pct": p["realized_pnl"] / cost[pid] * 100,
                "days": _days(p["open_date"], p["close_date"]) if p["open_date"] and p["close_date"] else None,
                "buys": buy_n[pid],
            }
        )

    wins = [r for r in rows if r["pnl"] > 0]
    losses = [r for r in rows if r["pnl"] <= 0]
    avg_win = st.mean([r["pnl"] for r in wins]) if wins else 0
    avg_loss = abs(st.mean([r["pnl"] for r in losses])) if losses else 0
    payoff = avg_win / avg_loss if avg_loss else None
    win_rate = len(wins) / len(rows) if rows else 0

    hold_days = [r["days"] for r in rows if r["days"] is not None]
    buckets = {"1-3": [], "4-10": [], "11-30": [], "31+": []}
    for r in rows:
        if r["days"] is None:
            continue
        k = "1-3" if r["days"] <= 3 else "4-10" if r["days"] <= 10 else "11-30" if r["days"] <= 30 else "31+"
        buckets[k].append(r["pnl"])

    fees = sum(t["fee"] or 0 for t in trades)
    turnover = sum(t["price"] * t["quantity"] for t in trades)

    sizes = [(r["cost"], r["pnl"]) for r in rows]
    sizes.sort()
    n = len(sizes) or 1
    size_tiers = {
        "最小1/3": sizes[: n // 3],
        "中间1/3": sizes[n // 3 : 2 * n // 3],
        "最大1/3": sizes[2 * n // 3 :],
    }

    single = [r["pnl"] for r in rows if r["buys"] == 1]
    multi = [r["pnl"] for r in rows if r["buys"] > 1]

    month = defaultdict(float)
    for r in rows:
        if r["close"]:
            month[r["close"][:7]] += r["pnl"]

    return {
        "generated_from": str(db_path),
        "closed_trades": len(rows),
        "win_rate": round(win_rate * 100, 1),
        "avg_win": round(avg_win),
        "avg_loss": round(avg_loss),
        "payoff": round(payoff, 3) if payoff else None,
        "expectancy": round(st.mean([r["pnl"] for r in rows])) if rows else 0,
        "realized_total": round(sum(r["pnl"] for r in rows)),
        "breakeven_win_rate": round(100 / (1 + payoff), 1) if payoff else None,
        "avg_win_pct": round(st.mean([r["pct"] for r in wins]), 2) if wins else None,
        "avg_loss_pct": round(st.mean([r["pct"] for r in losses]), 2) if losses else None,
        "hold_days_avg": round(st.mean(hold_days), 1) if hold_days else None,
        "hold_days_median": st.median(hold_days) if hold_days else None,
        "win_hold_days": round(st.mean([r["days"] for r in wins if r["days"] is not None]), 1) if wins else None,
        "loss_hold_days": round(st.mean([r["days"] for r in losses if r["days"] is not None]), 1) if losses else None,
        "by_hold": {k: {"n": len(v), "sum": round(sum(v)), "avg": round(st.mean(v)) if v else 0} for k, v in buckets.items()},
        "fees": round(fees),
        "turnover": round(turnover),
        "fee_ratio_pct": round(fees / turnover * 100, 3) if turnover else None,
        "avg_cost": round(st.mean([r["cost"] for r in rows])) if rows else None,
        "win_avg_cost": round(st.mean([r["cost"] for r in wins])) if wins else None,
        "loss_avg_cost": round(st.mean([r["cost"] for r in losses])) if losses else None,
        "size_tiers": {k: {"avg_cost": round(st.mean([x[0] for x in v])), "avg_pnl": round(st.mean([x[1] for x in v]))} for k, v in size_tiers.items() if v},
        "single_buy": {"n": len(single), "avg": round(st.mean(single)) if single else 0},
        "multi_buy": {"n": len(multi), "avg": round(st.mean(multi)) if multi else 0},
        "small_wins_under_2pct": sum(1 for r in wins if r["pct"] < 2),
        "top5_losses": round(sum(sorted([r["pnl"] for r in rows])[:5])),
        "worst": sorted(rows, key=lambda r: r["pnl"])[:5],
        "best": sorted(rows, key=lambda r: -r["pnl"])[:5],
        "monthly": {k: round(v) for k, v in sorted(month.items())},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--db", default=str(DB))
    args = ap.parse_args()

    r = analyze(Path(args.db))
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
        return

    print(f"清仓 {r['closed_trades']} 笔  胜率 {r['win_rate']}%  保本需 {r['breakeven_win_rate']}%")
    print(f"平均盈利 {r['avg_win']:,.0f}（{r['avg_win_pct']}%）  平均亏损 -{r['avg_loss']:,.0f}（{r['avg_loss_pct']}%）")
    print(f"盈亏比 {r['payoff']}  期望 {r['expectancy']:,.0f}/笔  合计 {r['realized_total']:,.0f}")
    print(f"持有：均值 {r['hold_days_avg']} 天 / 中位 {r['hold_days_median']} 天（盈利 {r['win_hold_days']} vs 亏损 {r['loss_hold_days']}）")
    print("按持有期：" + "  ".join(f"{k} {v['n']}笔 {v['avg']:,.0f}/笔" for k, v in r["by_hold"].items()))
    print(f"费用 {r['fees']:,.0f}（换手 {r['turnover']:,.0f} 的 {r['fee_ratio_pct']}%）")
    print(f"建仓额：盈利单 {r['win_avg_cost']:,} / 亏损单 {r['loss_avg_cost']:,}")
    print("仓位分档：" + "  ".join(f"{k} {v['avg_pnl']:,.0f}/笔" for k, v in r["size_tiers"].items()))
    print(f"单次买入 {r['single_buy']['n']}笔 {r['single_buy']['avg']:,.0f}/笔  多次加仓 {r['multi_buy']['n']}笔 {r['multi_buy']['avg']:,.0f}/笔")
    print(f"盈利 <2% 就卖：{r['small_wins_under_2pct']} 笔")


if __name__ == "__main__":
    main()
