#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""盘前简报数据采集 2026-12-03（基于 2026-12-02 收盘）"""
import os, sqlite3, statistics, json
from collections import defaultdict

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
cur = con.cursor()
m = sqlite3.connect(f'file:{META}?mode=ro', uri=True)
mc = m.cursor()

mx = cur.execute("SELECT MAX(timestamp), COUNT(*) FROM stock_1d_hfq_kdata").fetchone()
print("MAX timestamp =", mx[0], "| total rows =", mx[1])
dates_all = [r[0][:10] for r in cur.execute(
    "SELECT DISTINCT timestamp FROM stock_1d_hfq_kdata WHERE timestamp>='2026-10-15' ORDER BY timestamp")]
print("最近交易日序列:", dates_all[-10:])
latest = dates_all[-1]; prevday = dates_all[-2]
print(f"LATEST={latest} PREV={prevday}")

T, P = latest + ' 00:00:00', prevday + ' 00:00:00'
rows = cur.execute("SELECT code,close,volume,turnover,high,low FROM stock_1d_hfq_kdata WHERE timestamp=?", (T,)).fetchall()
prev = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (P,)).fetchall())
print("当日有效标的数 =", len(rows), "| 前一交易日 =", len(prev))

chg, turn = [], 0.0
for code, c, v, t, h, l in rows:
    p = prev.get(code)
    if p and p > 0 and c > 0:
        chg.append((code, (c / p - 1) * 100))
    turn += (t or 0)
up = sum(1 for _, x in chg if x > 0); dn = sum(1 for _, x in chg if x < 0); fl = len(chg) - up - dn
vals = [x for _, x in chg]
print("\n== %s 全市场 ==" % latest)
print("有效 %d | 涨 %d / 跌 %d / 平 %d | 涨跌比 %.2f" % (len(chg), up, dn, fl, up / max(dn, 1)))
print("中位 %.2f%% | 均值 %.2f%% | 涨停(>9%%): %d | 跌停(<-9%%): %d | 涨超5%%: %d | 跌超5%%: %d" % (
    statistics.median(vals), sum(vals) / len(vals),
    sum(1 for x in vals if x > 9), sum(1 for x in vals if x < -9),
    sum(1 for x in vals if x > 5), sum(1 for x in vals if x < -5)))
print("成交额合计 %.0f 亿" % (turn / 1e8))
vals_sorted = sorted(vals)
print("p10 %.2f%% p90 %.2f%%" % (vals_sorted[int(len(vals_sorted) * 0.1)], vals_sorted[int(len(vals_sorted) * 0.9)]))

turns = {}
for d in dates_all[-8:]:
    tt = cur.execute("SELECT SUM(turnover) FROM stock_1d_hfq_kdata WHERE timestamp=?", (d + ' 00:00:00',)).fetchone()[0] or 0
    turns[d] = tt / 1e8
    print("  成交额 %s = %.0f 亿" % (d, tt / 1e8))
ks = list(turns)
if len(ks) >= 2:
    print("成交额环比 %+.1f%%" % ((turns[ks[-1]] / turns[ks[-2]] - 1) * 100))
    if len(ks) >= 6:
        avg5p = sum(turns[k] for k in ks[-6:-1]) / 5
        print("前5日均额 %.0f 亿 | 当日/前5日均 %+.1f%%" % (avg5p, (turns[ks[-1]] / avg5p - 1) * 100))

print("\n== 近 6 个交易日每日宽度 ==")
for d in dates_all[-6:]:
    ds = [x for x in dates_all if x <= d]
    if len(ds) < 2: continue
    pv = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (ds[-2] + ' 00:00:00',)).fetchall())
    rr = cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d + ' 00:00:00',)).fetchall()
    vv = [(c / pv[k] - 1) * 100 for k, c in rr if k in pv and pv[k] > 0 and c > 0]
    u = sum(1 for x in vv if x > 0); dd = sum(1 for x in vv if x < 0)
    print("  %s 涨%4d/跌%4d 中位%+6.2f%% 成交%.0f亿" % (d, u, dd, statistics.median(vv), turns.get(d, 0)))

print("\n== 市场宽度（%s）==" % latest)
closes = {r[0]: r[1] for r in cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (T,)).fetchall()}
win = [d + ' 00:00:00' for d in dates_all[-20:]]
hist = defaultdict(list)
for d in win:
    for code, c in cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d,)).fetchall():
        hist[code].append(c)
above20 = sum(1 for c, seq in hist.items() if len(seq) >= 20 and closes.get(c, 0) > sum(seq[-20:]) / 20)
above5 = sum(1 for c, seq in hist.items() if len(seq) >= 5 and closes.get(c, 0) > sum(seq[-5:]) / 5)
print("站上 MA20: %d / %d = %.1f%% | 站上 MA5: %d = %.1f%%" % (
    above20, len(hist), above20 / max(len(hist), 1) * 100, above5, above5 / max(len(hist), 1) * 100))

# ---- 板块（申万一级本地成分等权）
print("\n== 申万一级板块（成分等权）==")
ind = {c: i for c, i in mc.execute("SELECT code, industry FROM stock_industry")}
print("行业映射覆盖 %d 只" % len(ind))

d5 = dates_all[-6] if len(dates_all) >= 6 else dates_all[0]
d20 = dates_all[-21] if len(dates_all) >= 21 else dates_all[0]
print("窗口: 5日基准 %s, 20日基准 %s, 末日 %s" % (d5, d20, latest))
close5 = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d5 + ' 00:00:00',)).fetchall())
close20 = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d20 + ' 00:00:00',)).fetchall())

agg = defaultdict(lambda: {'r1': [], 'r5': [], 'r20': [], 'up': 0, 'dn': 0})
for code, c, v, t, h, l in rows:
    name = ind.get(code)
    if not name: continue
    a = agg[name]
    if code in prev and prev[code] > 0:
        r = (c / prev[code] - 1) * 100
        a['r1'].append(r)
        if r > 0: a['up'] += 1
        elif r < 0: a['dn'] += 1
    if code in close5 and close5[code] > 0:
        a['r5'].append((c / close5[code] - 1) * 100)
    if code in close20 and close20[code] > 0:
        a['r20'].append((c / close20[code] - 1) * 100)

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
rank5 = {r['ind']: i + 1 for i, r in enumerate(r5s)}
rank20 = {r['ind']: i + 1 for i, r in enumerate(r20s)}
print("\n--- 5日涨幅榜(前8) ---")
for r in r5s[:8]:
    print("%-8s 5日%+7.2f%%(中位%+7.2f%%) 20日%+7.2f%% 单日%+6.2f%% 涨%d/跌%d (n=%d)" % (
        r['ind'], r['r5'], r['r5m'], r['r20'], r['r1'], r['up'], r['dn'], r['n']))
print("\n--- 5日跌幅榜(后6) ---")
for r in r5s[-6:]:
    print("%-8s 5日%+7.2f%% 20日%+7.2f%% 单日%+6.2f%% (n=%d)" % (r['ind'], r['r5'], r['r20'], r['r1'], r['n']))
print("\n--- 20日涨幅榜(前8) ---")
for r in r20s[:8]:
    print("%-8s 20日%+7.2f%% 5日%+7.2f%% 单日%+6.2f%% (n=%d)" % (r['ind'], r['r20'], r['r5'], r['r1'], r['n']))
print("\n--- 20日跌幅榜(后5) ---")
for r in r20s[-5:]:
    print("%-8s 20日%+7.2f%% 5日%+7.2f%% 单日%+6.2f%% (n=%d)" % (r['ind'], r['r20'], r['r5'], r['r1'], r['n']))
print("行业数 =", len(res), "| 5日正收益行业数 =", sum(1 for r in res if r['r5'] > 0), "| 5日正中位 %.2f%%" % statistics.median([r['r5'] for r in res]))
print("\n--- %s 单日最强/最弱 ---" % latest)
for r in sorted(res, key=lambda x: -x['r1'])[:6]:
    print("强 %-8s %+6.2f%% 涨%d/跌%d" % (r['ind'], r['r1'], r['up'], r['dn']))
for r in sorted(res, key=lambda x: x['r1'])[:3]:
    print("弱 %-8s %+6.2f%% 涨%d/跌%d" % (r['ind'], r['r1'], r['up'], r['dn']))
json.dump(res, open(os.path.expanduser('~/zvt-home/sector_1203.json'), 'w'), ensure_ascii=False)

# ---- 候选跟踪：12-01 报告 + 11-30 报告 + 11-27 报告
print("\n== 候选跟踪（现价=%s 收盘）==" % latest)
pool = {
    # 12-02 报告 4 只
    '301119': ('正强股份', 24.41, '2026-12-01', '二买'),
    '301337': ('亚华电子', 22.42, '2026-12-01', '二买'),
    '300380': ('安硕信息', 23.94, '2026-12-01', '二买'),
    '300377': ('赢时胜', 13.16, '2026-12-01', '二买'),
    # 12-01 报告 1 只
    '600057': ('厦门象屿', 5.71, '2026-11-25', '类二买'),
    # 延续观察
    '300783': ('三只松鼠', 16.44, '2026-11-26', '二买'),
    '601088': ('中国神华', 49.80, '2026-11-17', '类二买'),
}
out = []
for code, (nm, buy, tdate, struct) in pool.items():
    h = cur.execute("SELECT timestamp,close,high,low,volume,turnover FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 8", (code,)).fetchall()
    if not h:
        print(code, nm, "无数据"); continue
    c = h[0][1]
    d1 = (c / h[1][1] - 1) * 100 if len(h) > 1 and h[1][1] else 0
    dist = (c / buy - 1) * 100
    avg5 = sum(x[4] for x in h[1:6]) / max(len(h[1:6]), 1)
    vr = h[0][4] / avg5 if avg5 else 0
    i = ind.get(code, '?')
    out.append({'code': code, 'name': nm, 'buy': buy, 'close': c, 'chg': round(d1, 2), 'dist': round(dist, 2),
                'vr': round(vr, 2), 'ind': i, 'struct': struct, 'trigger': tdate,
                'rank5': rank5.get(i), 'rank20': rank20.get(i),
                'broken': c < buy, 'seq': [round(x[1], 2) for x in reversed(h)],
                'low': round(h[0][3], 2), 'high': round(h[0][2], 2), 'date': h[0][0][:10],
                'turn': round((h[0][5] or 0) / 1e8, 2)})
out.sort(key=lambda x: x['dist'])
for o in out:
    flag = '破位' if o['broken'] else ('失效·追高>10%' if o['dist'] > 10 else '有效')
    print("%s %-5s 买点%8.2f 现价%8.2f 距%+7.2f%% 单日%+6.2f%% 量比%.2f %-6s %-4s #5日%s #20日%s %s 触发%s 成交%.2f亿 近8日%s" % (
        o['code'], o['name'], o['buy'], o['close'], o['dist'], o['chg'], o['vr'], o['ind'], o['struct'],
        o['rank5'], o['rank20'], flag, o['trigger'], o['turn'], o['seq']))
json.dump(out, open(os.path.expanduser('~/zvt-home/track_1203.json'), 'w'), ensure_ascii=False)

print("\n== 候选均线 ==")
for o in out:
    code = o['code']
    h = cur.execute("SELECT close,timestamp FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 60", (code,)).fetchall()
    if len(h) < 60:
        print(code, "历史不足60日:", len(h))
        continue
    cs = [x[0] for x in h]
    ma5, ma10, ma20, ma60 = [sum(cs[:n]) / n for n in (5, 10, 20, 60)]
    bull = ma5 > ma10 > ma20 > ma60
    print("%s %-5s MA5 %.2f MA10 %.2f MA20 %.2f MA60 %.2f | 多头排列=%s | vs MA20 %+.2f%%" % (
        code, o['name'], ma5, ma10, ma20, ma60, bull, (cs[0] / ma20 - 1) * 100))
con.close(); m.close()
print("\nDB OK")
