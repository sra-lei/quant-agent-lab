import sqlite3, os, statistics, json

BASE = os.path.expanduser("~/zvt-home/data/em")
TS = "2026-12-04 00:00:00"
con = sqlite3.connect(os.path.join(BASE, "em_stock_1d_kdata.db"))

today = dict(con.execute("SELECT entity_id, close FROM stock_1d_kdata WHERE timestamp=?", (TS,)))
prev = dict(con.execute("SELECT entity_id, close FROM stock_1d_kdata WHERE timestamp='2026-12-03 00:00:00'"))
turn = dict(con.execute("SELECT entity_id, turnover FROM stock_1d_kdata WHERE timestamp=?", (TS,)))
turn_prev = dict(con.execute("SELECT entity_id, turnover FROM stock_1d_kdata WHERE timestamp='2026-12-03 00:00:00'"))

chgs, chg_map = [], {}
for eid, c in today.items():
    p = prev.get(eid)
    if p and p > 0 and c:
        r = c / p - 1
        chgs.append(r); chg_map[eid] = r

up = sum(1 for x in chgs if x > 0); dn = sum(1 for x in chgs if x < 0); flat = len(chgs) - up - dn
print("样本", len(chgs), "| 涨", up, "跌", dn, "平", flat, "| 中位 %.2f%%" % (statistics.median(chgs) * 100))
print("跌停级(<-9.8%%):", sum(1 for x in chgs if x < -0.098), "| 涨停级(>9.8%%):", sum(1 for x in chgs if x > 0.098))
print("成交额: 今日 %.0f 亿 / 昨日 %.0f 亿" % (sum(turn.values()) / 1e8, sum(turn_prev.values()) / 1e8))

# industry median (shenwan level1 via meta db)
meta = sqlite3.connect(os.path.join(BASE, "em_stock_meta.db"))
code_ind = {}
try:
    for code, ind in meta.execute("SELECT code, industry FROM stock_industry"):
        code_ind[code] = ind
except Exception as e:
    print("industry err", e)
code_of = dict(con.execute("SELECT DISTINCT entity_id, code FROM stock_1d_kdata"))
by = {}
for eid, r in chg_map.items():
    ind = code_ind.get(code_of.get(eid))
    if ind:
        by.setdefault(ind, []).append(r)
rank = sorted(((statistics.median(v) * 100, len(v), k) for k, v in by.items() if len(v) >= 5))
print("\n申万一级 今日中位 最弱5:")
for m, n, k in rank[:5]:
    print("  %-8s %+6.2f%% (n=%d)" % (k, m, n))
print("最强5:")
for m, n, k in rank[-5:][::-1]:
    print("  %-8s %+6.2f%% (n=%d)" % (k, m, n))

# MA20 stand ratio (raw)
import collections
rows = con.execute("SELECT entity_id, close FROM stock_1d_kdata WHERE timestamp>='2026-11-01' ORDER BY entity_id, timestamp").fetchall()
series = collections.defaultdict(list)
for eid, c in rows:
    series[eid].append(c)
above20 = tot = 0
for eid, s in series.items():
    if len(s) >= 20 and eid in today:
        ma20 = sum(s[-20:]) / 20
        tot += 1
        if s[-1] > ma20:
            above20 += 1
print("\n站上 MA20 比例: %.1f%% (n=%d)" % (above20 / tot * 100 if tot else 0, tot))
con.close(); meta.close()
