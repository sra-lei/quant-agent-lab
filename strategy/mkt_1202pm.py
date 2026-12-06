#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""盘后市场宽度 2026-12-02（当日收盘口径）"""
import os, sqlite3, statistics, json
from collections import defaultdict

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
cur = con.cursor()
m = sqlite3.connect(f'file:{META}?mode=ro', uri=True)
mc = m.cursor()

dates_all = [r[0][:10] for r in cur.execute(
    "SELECT DISTINCT timestamp FROM stock_1d_hfq_kdata WHERE timestamp>='2026-11-01' ORDER BY timestamp")]
latest = dates_all[-1]; prevday = dates_all[-2]
print(f"LATEST={latest} PREV={prevday} 序列={dates_all[-6:]}")

T, P = latest + ' 00:00:00', prevday + ' 00:00:00'
rows = cur.execute("SELECT code,open,close,high,low,volume,turnover FROM stock_1d_hfq_kdata WHERE timestamp=?", (T,)).fetchall()
prev = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (P,)).fetchall())
print("当日标的 %d | 前日 %d" % (len(rows), len(prev)))

chg, turn = [], 0.0
for code, o, c, h, l, v, t in rows:
    p = prev.get(code)
    if p and p > 0 and c > 0:
        chg.append((code, (c / p - 1) * 100))
    turn += (t or 0)
up = sum(1 for _, x in chg if x > 0); dn = sum(1 for _, x in chg if x < 0); fl = len(chg) - up - dn
vals = sorted(x for _, x in chg)
print("\n== %s 全市场 ==" % latest)
print("有效 %d | 涨 %d / 跌 %d / 平 %d | 涨跌比 %.2f" % (len(chg), up, dn, fl, up / max(dn, 1)))
print("中位 %+.2f%% | 均值 %+.2f%% | 涨停(>9%%): %d | 跌停(<-9%%): %d | 涨超5%%: %d | 跌超5%%: %d" % (
    statistics.median(vals), statistics.mean(vals),
    sum(1 for x in vals if x > 9), sum(1 for x in vals if x < -9),
    sum(1 for x in vals if x > 5), sum(1 for x in vals if x < -5)))
print("p10 %+.2f%% p90 %+.2f%%" % (vals[int(len(vals)*0.1)], vals[int(len(vals)*0.9)]))
print("成交额合计 %.0f 亿" % (turn / 1e8))

turns = {}
for d in dates_all[-8:]:
    tt = cur.execute("SELECT SUM(turnover) FROM stock_1d_hfq_kdata WHERE timestamp=?", (d + ' 00:00:00',)).fetchone()[0] or 0
    turns[d] = tt / 1e8
ks = list(turns)
print("成交额系列:", {k: round(v) for k, v in turns.items()})
print("环比 %+.1f%%" % ((turns[ks[-1]] / turns[ks[-2]] - 1) * 100))
avg5p = sum(turns[k] for k in ks[-6:-1]) / 5
print("前5日均 %.0f 亿 | 当日/前5日均 %+.1f%%" % (avg5p, (turns[ks[-1]] / avg5p - 1) * 100))

print("\n== 近 6 日宽度 ==")
for d in dates_all[-6:]:
    pv = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d + ' 00:00:00',)).fetchall())
    idx = dates_all.index(d)
    if idx == 0: continue
    pv = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (dates_all[idx-1] + ' 00:00:00',)).fetchall())
    rr = cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d + ' 00:00:00',)).fetchall()
    vv = [(c / pv[k] - 1) * 100 for k, c in rr if k in pv and pv[k] > 0 and c > 0]
    u = sum(1 for x in vv if x > 0); dd = sum(1 for x in vv if x < 0)
    print("  %s 涨%4d/跌%4d 中位%+6.2f%% 成交%.0f亿" % (d, u, dd, statistics.median(vv), turns.get(d, 0)))

# 宽度 MA20/MA5
closes = {r[0]: r[1] for r in cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (T,)).fetchall()}
win = [d + ' 00:00:00' for d in dates_all[-22:]]
hist = defaultdict(list)
for d in win:
    for code_, c in cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d,)).fetchall():
        hist[code_].append(c)
above20 = sum(1 for c, seq in hist.items() if len(seq) >= 20 and closes.get(c, 0) > sum(seq[-20:]) / 20)
above5 = sum(1 for c, seq in hist.items() if len(seq) >= 5 and closes.get(c, 0) > sum(seq[-5:]) / 5)
print("\n站上 MA20: %d / %d = %.1f%% | 站上 MA5: %d = %.1f%%" % (
    above20, len(hist), above20 / max(len(hist), 1) * 100, above5, above5 / max(len(hist), 1) * 100))

# 板块
ind = {c: i for c, i in mc.execute("SELECT code, industry FROM stock_industry")}
d5 = dates_all[-6]; d20 = dates_all[-21] if len(dates_all) >= 21 else dates_all[0]
close5 = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d5 + ' 00:00:00',)).fetchall())
close20 = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d20 + ' 00:00:00',)).fetchall())
agg = defaultdict(lambda: {'r1': [], 'r5': [], 'r20': [], 'up': 0, 'dn': 0})
for code, o, c, h, l, v, t in rows:
    nm = ind.get(code)
    if not nm: continue
    a = agg[nm]
    if code in prev and prev[code] > 0:
        r = (c / prev[code] - 1) * 100
        a['r1'].append(r)
        if r > 0: a['up'] += 1
        elif r < 0: a['dn'] += 1
    if code in close5 and close5[code] > 0: a['r5'].append((c / close5[code] - 1) * 100)
    if code in close20 and close20[code] > 0: a['r20'].append((c / close20[code] - 1) * 100)
res = []
for k, v in agg.items():
    if len(v['r5']) < 5: continue
    res.append({'ind': k, 'r1': statistics.median(v['r1']) if v['r1'] else 0,
                'r1m': statistics.mean(v['r1']) if v['r1'] else 0,
                'r5': statistics.median(v['r5']), 'r20': statistics.median(v['r20']) if v['r20'] else 0,
                'up': v['up'], 'dn': v['dn'], 'n': len(v['r5'])})
r5s = sorted(res, key=lambda x: -x['r5']); r20s = sorted(res, key=lambda x: -x['r20'])
r1s = sorted(res, key=lambda x: -x['r1'])
rank5 = {r['ind']: i+1 for i, r in enumerate(r5s)}
rank20 = {r['ind']: i+1 for i, r in enumerate(r20s)}
rank1 = {r['ind']: i+1 for i, r in enumerate(r1s)}
print("\n--- 单日最强 8 ---")
for r in r1s[:8]:
    print("强 %-8s %+6.2f%% 涨%d/跌%d 5日%+6.2f%%(#%d) 20日%+6.2f%%(#%d)" % (
        r['ind'], r['r1'], r['up'], r['dn'], r['r5'], rank5[r['ind']], r['r20'], rank20[r['ind']]))
print("--- 单日最弱 5 ---")
for r in r1s[-5:]:
    print("弱 %-8s %+6.2f%% 涨%d/跌%d 5日%+6.2f%%(#%d)" % (r['ind'], r['r1'], r['up'], r['dn'], r['r5'], rank5[r['ind']]))
print("\n--- 5日最强 8 ---")
for r in r5s[:8]:
    print("%-8s 5日%+7.2f%% 20日%+7.2f%% 单日%+6.2f%%(#%d) n=%d" % (r['ind'], r['r5'], r['r20'], r['r1'], rank1[r['ind']], r['n']))
print("--- 5日最弱 5 ---")
for r in r5s[-5:]:
    print("%-8s 5日%+7.2f%% 20日%+7.2f%% 单日%+6.2f%%(#%d)" % (r['ind'], r['r5'], r['r20'], r['r1'], rank1[r['ind']]))
print("\n--- 20日最强 5 ---")
for r in r20s[:5]:
    print("%-8s 20日%+7.2f%% 5日%+7.2f%% 单日%+6.2f%%" % (r['ind'], r['r20'], r['r5'], r['r1']))
print("行业数 %d | 5日正收益 %d | 5日正中位 %+.2f%% | 单日正收益 %d" % (
    len(res), sum(1 for r in res if r['r5'] > 0), statistics.median([r['r5'] for r in res]),
    sum(1 for r in res if r['r1'] > 0)))
json.dump(res, open(os.path.expanduser('~/zvt-home/sec_1202pm.json'), 'w'), ensure_ascii=False)

# 候选跟踪
print("\n== 候选跟踪（当日收盘）==")
pool = {
    '600057': ('厦门象屿', 5.71, '2026-11-25', '类二买'),
    '002124': ('天邦食品', 2.07, '2026-11-27', '二买'),
    '300783': ('三只松鼠', 16.44, '2026-11-26', '二买'),
    '600751': ('海航科技', 2.54, '2026-11-26', '二买'),
    '601088': ('中国神华', 49.80, '2026-11-17', '类二买'),
    '301265': ('华新科技', 22.40, '2026-11-25', '二买'),
}
out = []
for code, (nm, buy, tdate, struct) in pool.items():
    h = cur.execute("SELECT timestamp,open,close,high,low,volume,turnover FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 61", (code,)).fetchall()
    if not h:
        print(code, nm, "无数据"); continue
    c = h[0][2]
    d1 = (c / h[1][2] - 1) * 100 if len(h) > 1 and h[1][2] else 0
    dist = (c / buy - 1) * 100
    avg5 = sum(x[5] for x in h[1:6]) / max(len(h[1:6]), 1)
    vr = h[0][5] / avg5 if avg5 else 0
    cs = [x[2] for x in h]
    ma5, ma10, ma20, ma60 = [sum(cs[:n]) / n for n in (5, 10, 20, 60)]
    bull = ma5 > ma10 > ma20 > ma60
    i = ind.get(code, '?')
    o = {'code': code, 'name': nm, 'buy': buy, 'close': round(c, 2), 'chg': round(d1, 2),
         'dist': round(dist, 2), 'vr': round(vr, 2), 'ind': i, 'struct': struct, 'trigger': tdate,
         'rank5': rank5.get(i), 'rank20': rank20.get(i), 'rank1': rank1.get(i),
         'broken': c < buy, 'low': round(h[0][4], 2), 'high': round(h[0][3], 2),
         'ma5': round(ma5, 2), 'ma10': round(ma10, 2), 'ma20': round(ma20, 2), 'ma60': round(ma60, 2),
         'bull': bull, 'vs_ma20': round((c / ma20 - 1) * 100, 2)}
    out.append(o)
    flag = '破位' if o['broken'] else ('失效·追高>10%' if o['dist'] > 10 else '有效')
    print("%s %-5s 买点%8.2f 收%8.2f 距%+7.2f%% 单日%+6.2f%% 量比%.2f %-5s 板块#1日%s/#5日%s/#20日%s %s | MA20 %+.2f%% 多头=%s 触发%s" % (
        code, nm, buy, c, dist, d1, vr, i, o['rank1'], o['rank5'], o['rank20'], flag, o['vs_ma20'], bull, tdate))
json.dump(out, open(os.path.expanduser('~/zvt-home/track_1202pm.json'), 'w'), ensure_ascii=False)
con.close(); m.close()
print("\nOK")
