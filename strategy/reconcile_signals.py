#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reconcile detail_YYYYMMDD.json 的触发日期/二买点/结构 与 库内当日收盘：
dist_pct = 当日close / buy_low - 1；stop = buy_low*0.98；broken = close < buy_low。
输出四组：保留 / 破位 / 追高(>10%) / 异常。写 JSON 供后续汇总。
"""
import json, os, sqlite3, sys
from datetime import datetime

DATE = os.environ.get("TRADE_DATE", datetime.now().strftime("%Y-%m-%d"))
D8 = DATE.replace("-", "")
DJ = os.path.expanduser("~/zvt-home/detail_%s.json" % D8)
DB = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")
FULL = "--full" in sys.argv   # 不截断（默认服务报告只需前 10）

recs = json.load(open(DJ))
con = sqlite3.connect(DB)
close = {}
low = {}
for code, c, l in con.execute(
        "SELECT code, close, low FROM stock_1d_hfq_kdata WHERE timestamp=?", (DATE + " 00:00:00",)):
    close[code] = float(c); low[code] = float(l)
con.close()

keep, broken, chase, bad = [], [], [], []
for r in recs:
    code = r.get("code")
    if r.get("err") or not r.get("buy_low") or code not in close:
        r["reason"] = r.get("err") or ("无二买点" if not r.get("buy_low") else "库内无当日收盘")
        bad.append(r); continue
    c = close[code]; bl = float(r["buy_low"])
    r["today_close"] = round(c, 2)
    r["today_low"] = round(low.get(code, 0), 2)
    r["dist_pct"] = round((c / bl - 1) * 100, 2)
    r["stop"] = round(bl * 0.98, 2)
    r["chg_pct"] = None
    if c < bl:
        r["reason"] = "今日收盘跌破二买点"
        broken.append(r)
    elif r["dist_pct"] > 10:
        r["reason"] = "距入场价 >10%（追高）"
        chase.append(r)
    else:
        keep.append(r)

for grp in (keep, broken, chase, bad):
    grp.sort(key=lambda x: -(x.get("strength") or 0))

def show(t, arr):
    print("\n== %s (%d) ==" % (t, len(arr)))
    lim = len(arr) if FULL else 10
    for r in arr[:lim]:
        print("  %-6s %-6s 力度%.4f 触发%-10s 二买%-8s 今收%-8s 距入场%7s%% 结构%-8s %s" % (
            r.get("code"), (r.get("name") or "")[:6], r.get("strength") or 0,
            r.get("trigger_date", "-"), r.get("buy_low", "-"), r.get("today_close", "-"),
            r.get("dist_pct", "-"), r.get("struct", "-"), r.get("reason", "")))

show("保留（在入场区间内且未破位）", keep)
show("破位（今收 < 二买点）", broken)
show("追高（距入场 >10%）", chase)
show("异常/无结构", bad)

out = os.path.expanduser("~/zvt-home/reconciled_%s.json" % D8)
json.dump(dict(date=DATE, keep=keep, broken=broken, chase=chase, bad=bad),
          open(out, "w"), ensure_ascii=False, indent=1, default=str)
print("\nWROTE", out, "| keep=%d broken=%d chase=%d bad=%d" % (len(keep), len(broken), len(chase), len(bad)))
