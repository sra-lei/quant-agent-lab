#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""盘前简报 2026-12-04（基于 2026-12-03 收盘）"""
import os, sqlite3, statistics, json
from collections import defaultdict

DBH = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
DBR = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
h = sqlite3.connect(f'file:{DBH}?mode=ro', uri=True); hc = h.cursor()
r = sqlite3.connect(f'file:{DBR}?mode=ro', uri=True); rc = r.cursor()
m = sqlite3.connect(f'file:{META}?mode=ro', uri=True); mc = m.cursor()

mx = hc.execute("SELECT MAX(timestamp), COUNT(*) FROM stock_1d_hfq_kdata").fetchone()
rawmx = rc.execute("SELECT MAX(timestamp), COUNT(*) FROM stock_1d_kdata").fetchone()
print("HFQ max=%s rows=%d | RAW max=%s rows=%d" % (mx[0], mx[1], rawmx[0], rawmx[1]))
dates = [x[0][:10] for x in hc.execute(
    "SELECT DISTINCT timestamp FROM stock_1d_hfq_kdata WHERE timestamp>='2026-10-20' ORDER BY timestamp")]
latest, prev = dates[-1], dates[-2]
print("最近交易日:", dates[-8:])
print("LATEST=%s PREV=%s" % (latest, prev))
T, P = latest + ' 00:00:00', prev + ' 00:00:00'

rows = hc.execute("SELECT code,close,volume,turnover,high,low FROM stock_1d_hfq_kdata WHERE timestamp=?", (T,)).fetchall()
prevmap = dict(hc.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (P,)).fetchall())
print("当日股票数=%d 前日=%d" % (len(rows), len(prevmap)))

chg = []; turn = 0.0
for code, c, v, t, hi, lo in rows:
    p = prevmap.get(code)
    if p and p > 0 and c > 0: chg.append((c / p - 1) * 100)
    turn += (t or 0)
up = sum(1 for x in chg if x > 0); dn = sum(1 for x in chg if x < 0); fl = len(chg) - up - dn
print("\n== %s 全市场 ==" % latest)
print("有效%d 涨%d/跌%d/平%d 涨跌比%.2f 中位%+.2f%% 均值%+.2f%%" % (
    len(chg), up, dn, fl, up / max(dn, 1), statistics.median(chg), sum(chg) / len(chg)))
print("涨停(>9%%)%d 跌停(<-9%%)%d 涨超5%%%d 跌超5%%%d" % (
    sum(1 for x in chg if x > 9), sum(1 for x in chg if x < -9),
    sum(1 for x in chg if x > 5), sum(1 for x in chg if x < -5)))
s = sorted(chg)
print("p10 %+.2f%% p90 %+.2f%%" % (s[int(len(s) * .1)], s[int(len(s) * .9)]))
print("成交额合计 %.0f 亿" % (turn / 1e8))

turns = {}
for d in dates[-8:]:
    tt = hc.execute("SELECT SUM(turnover) FROM stock_1d_hfq_kdata WHERE timestamp=?", (d + ' 00:00:00',)).fetchone()[0] or 0
    turns[d] = tt / 1e8
ks = list(turns)
print("成交额序列:", {k: round(v) for k, v in turns.items()})
print("成交额环比 %+.1f%%" % ((turns[ks[-1]] / turns[ks[-2]] - 1) * 100))
avg5p = sum(turns[k] for k in ks[-6:-1]) / 5
print("前5日均 %.0f 亿 | 当日/前5日均 %+.1f%%" % (avg5p, (turns[ks[-1]] / avg5p - 1) * 100))

print("\n== 近6日宽度节奏 ==")
for d in dates[-6:]:
    ds = [x for x in dates if x <= d]
    pv = dict(hc.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (ds[-2] + ' 00:00:00',)).fetchall())
    rr = hc.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d + ' 00:00:00',)).fetchall()
    vv = [(c / pv[k] - 1) * 100 for k, c in rr if k in pv and pv[k] > 0 and c > 0]
    print("  %s 涨%4d/跌%4d 中位%+6.2f%% 成交%.0f亿" % (
        d, sum(1 for x in vv if x > 0), sum(1 for x in vv if x < 0), statistics.median(vv), turns.get(d, 0)))

print("\n== 宽度（站上均线比例）==")
closes = {c: v for c, v in hc.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (T,)).fetchall()}
hist = defaultdict(list)
for d in [x + ' 00:00:00' for x in dates[-25:]]:
    for code, c in hc.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d,)).fetchall():
        hist[code].append(c)
a20 = sum(1 for c, seq in hist.items() if len(seq) >= 20 and closes.get(c, 0) > sum(seq[-20:]) / 20)
a5 = sum(1 for c, seq in hist.items() if len(seq) >= 5 and closes.get(c, 0) > sum(seq[-5:]) / 5)
print("站上MA20 %d/%d = %.1f%% | 站上MA5 %.1f%%" % (a20, len(hist), a20 / max(len(hist), 1) * 100, a5 / max(len(hist), 1) * 100))

# ---- 板块
ind = {c: i for c, i in mc.execute("SELECT code, industry FROM stock_industry")}
print("\n行业映射 %d 只" % len(ind))
d5 = dates[-6]; d20 = dates[-21]
c5 = dict(hc.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d5 + ' 00:00:00',)).fetchall())
c20 = dict(hc.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d20 + ' 00:00:00',)).fetchall())
print("窗口: 5日基准 %s | 20日基准 %s | 末日 %s" % (d5, d20, latest))
agg = defaultdict(lambda: {'r1': [], 'r5': [], 'r20': [], 'up': 0, 'dn': 0})
for code, c, v, t, hi, lo in rows:
    nm = ind.get(code)
    if not nm: continue
    a = agg[nm]
    if code in prevmap and prevmap[code] > 0:
        x = (c / prevmap[code] - 1) * 100; a['r1'].append(x)
        if x > 0: a['up'] += 1
        elif x < 0: a['dn'] += 1
    if code in c5 and c5[code] > 0: a['r5'].append((c / c5[code] - 1) * 100)
    if code in c20 and c20[code] > 0: a['r20'].append((c / c20[code] - 1) * 100)
res = []
for k, v in agg.items():
    if len(v['r5']) < 5: continue
    res.append({'ind': k, 'r1': statistics.mean(v['r1']) if v['r1'] else 0,
                'r1m': statistics.median(v['r1']) if v['r1'] else 0,
                'r5': statistics.mean(v['r5']), 'r5m': statistics.median(v['r5']),
                'r20': statistics.mean(v['r20']) if v['r20'] else 0,
                'r20m': statistics.median(v['r20']) if v['r20'] else 0,
                'up': v['up'], 'dn': v['dn'], 'n': len(v['r5'])})
r5s = sorted(res, key=lambda x: -x['r5']); r20s = sorted(res, key=lambda x: -x['r20'])
rank5 = {x['ind']: i + 1 for i, x in enumerate(r5s)}
rank20 = {x['ind']: i + 1 for i, x in enumerate(r20s)}
print("\n--- 5日涨幅榜 Top8 ---")
for x in r5s[:8]:
    print("%-6s 5日%+7.2f%%(中%+6.2f%%) 20日%+7.2f%%(#%d) 单日%+6.2f%% 涨%d/跌%d n=%d" % (
        x['ind'], x['r5'], x['r5m'], x['r20'], rank20[x['ind']], x['r1'], x['up'], x['dn'], x['n']))
print("--- 20日涨幅榜 Top8 ---")
for x in r20s[:8]:
    print("%-6s 20日%+7.2f%% 5日%+7.2f%%(#%d) 单日%+6.2f%% n=%d" % (
        x['ind'], x['r20'], x['r5'], rank5[x['ind']], x['r1'], x['n']))
print("--- 单日最强/最弱 ---")
for x in sorted(res, key=lambda x: -x['r1'])[:6]:
    print("强 %-6s %+6.2f%% 涨%d/跌%d" % (x['ind'], x['r1'], x['up'], x['dn']))
for x in sorted(res, key=lambda x: x['r1'])[:5]:
    print("弱 %-6s %+6.2f%% 涨%d/跌%d" % (x['ind'], x['r1'], x['up'], x['dn']))
print("行业数%d 5日正收益%d 5日正中位%+.2f%%" % (len(res), sum(1 for x in res if x['r5'] > 0), statistics.median([x['r5'] for x in res])))
json.dump(res, open(os.path.expanduser('~/zvt-home/sector_1204.json'), 'w'), ensure_ascii=False)

# ---- 候选跟踪：12-03 报告 20 只 + 12-02 报告 4 只
print("\n== 候选跟踪（raw 真实价，现价=%s）==" % latest)
pool = []
for x in json.load(open(os.path.expanduser('~/zvt-home/final_20261203.json'))):
    pool.append((x['code'], x['name'], x['buy_raw'], x['trigger_date'], x['struct'], x['prev_low_raw'], '12-03报告'))
for code, nm, buy, td, st in [('301119', '正强股份', 24.41, '2026-12-01', '二买'),
                              ('300380', '安硕信息', 23.94, '2026-12-01', '二买'),
                              ('300377', '赢时胜', 13.16, '2026-12-01', '二买'),
                              ('301337', '亚华电子', 22.42, '2026-12-01', '二买')]:
    pool.append((code, nm, buy, td, st, None, '12-02报告'))

seen = set(); pool2 = []
for it in pool:
    if it[0] in seen: continue
    seen.add(it[0]); pool2.append(it)
print("候选去重后 %d 只（原始 %d）" % (len(pool2), len(pool)))
out = []
for code, nm, buy, td, st, plow, src in pool2:
    hh = rc.execute("SELECT timestamp,close,high,low,volume,turnover FROM stock_1d_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 10", (code,)).fetchall()
    if len(hh) < 3:
        print(code, nm, "数据不足", len(hh)); continue
    c = hh[0][1]; yc = hh[1][1]
    chg1 = (c / yc - 1) * 100 if yc else 0
    dist = (c / buy - 1) * 100
    avg5 = sum(x[4] for x in hh[1:6]) / max(len(hh[1:6]), 1)
    vr = hh[0][4] / avg5 if avg5 else 0
    i = ind.get(code, '?')
    ma = {n: round(sum(x[1] for x in hh[:n]) / n, 2) for n in (5, 10, 20) if len(hh) >= n}
    seq = [round(x[1], 2) for x in reversed(hh[:6])]
    out.append({'code': code, 'name': nm, 'buy': round(buy, 2), 'close': round(c, 2), 'chg': round(chg1, 2),
                'dist': round(dist, 2), 'vr': round(vr, 2), 'ind': i, 'struct': st, 'trigger': td, 'src': src,
                'prev_low': round(plow, 2) if plow else None, 'low': round(hh[0][3], 2), 'high': round(hh[0][2], 2),
                'turn': round((hh[0][5] or 0) / 1e8, 2), 'rank5': rank5.get(i), 'rank20': rank20.get(i),
                'ma': ma, 'seq': seq, 'broken': c < buy})
out.sort(key=lambda x: x['dist'])
print("%-6s %-5s %-7s 买点%8.2f 现价%8.2f 距%+7.2f%% 单日%+6.2f%% 量比%.2f %-6s %-3s #5日%-3s #20日%-3s %s 成交%.2f亿 近6日%s" % (
    '代码', '名称', '结构', 0, 0, 0, 0, 0, '', '', '', '', '', 0, ''))
kept = []
for o in out:
    flag = '破位' if o['broken'] else ('追高>10%' if o['dist'] > 10 else ('贴线>8%' if o['dist'] > 8 else '有效'))
    if not o['broken'] and o['dist'] <= 10: kept.append(o)
    print("%-6s %-5s %-7s 买点%8.2f 现价%8.2f 距%+7.2f%% 单日%+6.2f%% 量比%.2f %-6s %-3s #5日%-3s #20日%-3s %-8s 成交%.2f亿 %s" % (
        o['code'], o['name'], o['struct'], o['buy'], o['close'], o['dist'], o['chg'], o['vr'], o['ind'],
        o['struct'][:3], o['rank5'], o['rank20'], flag, o['turn'], o['seq']))
json.dump(out, open(os.path.expanduser('~/zvt-home/track_1204.json'), 'w'), ensure_ascii=False)

print("\n== 候选池板块共振 ==")
cnt = defaultdict(int)
for o in out:
    cnt[o['ind']] += 1
for k, v in sorted(cnt.items(), key=lambda x: -x[1]):
    row = next((x for x in res if x['ind'] == k), None)
    if row:
        print("%-6s %d只 | 5日%+6.2f%%(#%d/31) 20日%+6.2f%%(#%d) 单日%+5.2f%% 5日涨%d跌%d" % (
            k, v, row['r5'], rank5[k], row['r20'], rank20[k], row['r1'], row['up'], row['dn']))
    else:
        print("%-6s %d只 | 行业映射缺失" % (k, v))
print("\n有效(未破位且<=10%%) = %d / %d" % (len(kept), len(out)))
hc.close(); rc.close(); m.close()
print("DB OK")
