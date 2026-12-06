#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""盘前简报数据采集 2026-11-18（基于 11-17 收盘）"""
import os, sqlite3, statistics, json

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
cur = con.cursor()
m = sqlite3.connect(f'file:{META}?mode=ro', uri=True)
mc = m.cursor()

T, P = '2026-11-17 00:00:00', '2026-11-16 00:00:00'
rows = cur.execute("SELECT code,close,volume,turnover,high,low FROM stock_1d_hfq_kdata WHERE timestamp=?", (T,)).fetchall()
prev = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (P,)).fetchall())

chg, turn = [], 0.0
for code, c, v, t, h, l in rows:
    p = prev.get(code)
    if p and p > 0 and c > 0:
        chg.append((code, (c / p - 1) * 100))
    turn += (t or 0)
up = sum(1 for _, x in chg if x > 0); dn = sum(1 for _, x in chg if x < 0); fl = len(chg) - up - dn
vals = [x for _, x in chg]
print("== 11-17 全市场 ==")
print("有效 %d | 涨 %d / 跌 %d / 平 %d | 涨跌比 %.2f" % (len(chg), up, dn, fl, up / max(dn, 1)))
print("中位 %.2f%% | 均值 %.2f%% | 涨超9%%: %d | 跌超9%%: %d | 涨超5%%: %d | 跌超5%%: %d" % (
    statistics.median(vals), sum(vals) / len(vals),
    sum(1 for x in vals if x > 9), sum(1 for x in vals if x < -9),
    sum(1 for x in vals if x > 5), sum(1 for x in vals if x < -5)))
print("成交额合计 %.0f 亿" % (turn / 1e8))

# 前几日成交额环比
for d in ['2026-11-13', '2026-11-16', '2026-11-17']:
    tt = cur.execute("SELECT SUM(turnover) FROM stock_1d_hfq_kdata WHERE timestamp=?", (d + ' 00:00:00',)).fetchone()[0] or 0
    print("  成交额 %s = %.0f 亿" % (d, tt / 1e8))

# ---------- 板块（申万一级，本地成分等权）----------
print("\n== 申万一级板块（成分等权）==")
ind = {c: i for c, i in mc.execute("SELECT code, industry FROM stock_industry")}
print("行业映射覆盖 %d 只" % len(ind))

# 交易日序列
dates = [r[0][:10] for r in cur.execute("SELECT DISTINCT timestamp FROM stock_1d_hfq_kdata WHERE timestamp>='2026-09-20' ORDER BY timestamp")]
dates = [d for d in dates if d <= '2026-11-17']
d5 = dates[-6] if len(dates) >= 6 else dates[0]
d20 = dates[-21] if len(dates) >= 21 else dates[0]
print("窗口: 5日基准 %s, 20日基准 %s, 末日 %s (共%d个交易日)" % (d5, d20, dates[-1], len(dates)))

close5 = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d5 + ' 00:00:00',)).fetchall())
close20 = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d20 + ' 00:00:00',)).fetchall())

from collections import defaultdict
agg = defaultdict(lambda: {'r1': [], 'r5': [], 'r20': [], 'up': 0, 'dn': 0})
for code, c, *_ in rows:
    name = ind.get(code)
    if not name:
        continue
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
    if len(v['r5']) < 5:
        continue
    res.append({'ind': k, 'r1': statistics.mean(v['r1']) if v['r1'] else 0,
                'r5': statistics.mean(v['r5']), 'r20': statistics.mean(v['r20']) if v['r20'] else 0,
                'up': v['up'], 'dn': v['dn'], 'n': len(v['r5'])})
res.sort(key=lambda x: -x['r5'])
print("\n--- 5日涨幅榜(前8) ---")
for r in res[:8]:
    print("%-8s 5日%+7.2f%% 20日%+7.2f%% 单日%+6.2f%% 涨%d/跌%d (n=%d)" % (r['ind'], r['r5'], r['r20'], r['r1'], r['up'], r['dn'], r['n']))
print("\n--- 5日跌幅榜(后5) ---")
for r in res[-5:]:
    print("%-8s 5日%+7.2f%% 20日%+7.2f%% 单日%+6.2f%% 涨%d/跌%d (n=%d)" % (r['ind'], r['r5'], r['r20'], r['r1'], r['up'], r['dn'], r['n']))
print("\n--- 20日涨幅榜(前6) ---")
for r in sorted(res, key=lambda x: -x['r20'])[:6]:
    print("%-8s 20日%+7.2f%% 5日%+7.2f%% 单日%+6.2f%% (n=%d)" % (r['ind'], r['r20'], r['r5'], r['r1'], r['n']))
print("\n--- 11-17 单日最强/最弱 ---")
for r in sorted(res, key=lambda x: -x['r1'])[:5]:
    print("强 %-8s %+6.2f%% 涨%d/跌%d" % (r['ind'], r['r1'], r['up'], r['dn']))
for r in sorted(res, key=lambda x: x['r1'])[:3]:
    print("弱 %-8s %+6.2f%% 涨%d/跌%d" % (r['ind'], r['r1'], r['up'], r['dn']))

json.dump(res, open(os.path.expanduser('~/zvt-home/sector_1118.json'), 'w'), ensure_ascii=False)

# ---------- 个股跟踪 ----------
print("\n== 候选跟踪（现价=11-17收盘）==")
pool = {
 '301178': ('天亿马', 33.88), '300983': ('尤安设计', 34.55),
 '300746': ('汉嘉数智', 12.36), '300314': ('戴维医疗', 14.45),
 '600630': ('龙头股份', 6.49), '000892': ('欢瑞世纪', 4.61), '002062': ('宏润建设', 7.46),
 '002317': ('众生药业', 24.74), '600202': ('哈空调', 5.13), '301285': ('鸿日达', 73.99),
 '301278': ('快可电子', 26.77), '300688': ('创业黑马', 29.80), '301520': ('万邦医药', 57.08),
 '002238': ('天威视讯', 6.49), '600229': ('城市传媒', 5.68), '002329': ('皇氏集团', 3.60),
 '301479': ('弘景光电', 42.78), '002289': ('宇顺电子', 30.72), '002633': ('申科股份', 13.90),
 '301079': ('邵阳液压', 33.46), '603127': ('昭衍新药', 44.18),
}
out = []
for code, (nm, buy) in pool.items():
    hist = cur.execute("SELECT timestamp,close,high,low,volume FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 6", (code,)).fetchall()
    if not hist:
        print(code, nm, "无数据"); continue
    c = hist[0][1]
    d1 = (c / hist[1][1] - 1) * 100 if len(hist) > 1 and hist[1][1] else 0
    dist = (c / buy - 1) * 100
    avg5 = sum(h[4] for h in hist[1:]) / max(len(hist) - 1, 1)
    vr = hist[0][4] / avg5 if avg5 else 0
    out.append({'code': code, 'name': nm, 'buy': buy, 'close': c, 'chg': d1, 'dist': dist,
                'vr': vr, 'ind': ind.get(code, '?'), 'seq': [round(h[1], 2) for h in reversed(hist)]})
out.sort(key=lambda x: x['dist'])
for o in out:
    print("%s %-5s 买点%7.2f 现价%7.2f 距%+7.2f%% 单日%+6.2f%% 量比%.2f %-6s %s" % (
        o['code'], o['name'], o['buy'], o['close'], o['dist'], o['chg'], o['vr'], o['ind'], o['seq']))
json.dump(out, open(os.path.expanduser('~/zvt-home/track_1118.json'), 'w'), ensure_ascii=False)
con.close(); m.close()
