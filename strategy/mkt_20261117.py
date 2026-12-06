#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, sqlite3, statistics

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(DB)
cur = con.cursor()

rows = cur.execute("""SELECT code, close, volume, turnover FROM stock_1d_hfq_kdata
                      WHERE timestamp='2026-11-17 00:00:00'""").fetchall()
prev = dict(cur.execute("""SELECT code, close FROM stock_1d_hfq_kdata
                           WHERE timestamp='2026-11-16 00:00:00'""").fetchall())
chg = []
turn = 0.0
for code, c, v, t in rows:
    p = prev.get(code)
    if p and p > 0 and c > 0:
        chg.append((code, (c / p - 1) * 100))
    turn += (t or 0)
up = sum(1 for _, x in chg if x > 0)
dn = sum(1 for _, x in chg if x < 0)
fl = len(chg) - up - dn
vals = [x for _, x in chg]
print("11-17 全市场: %d 只有效 | 涨 %d / 跌 %d / 平 %d | 涨跌比 %.2f" % (len(chg), up, dn, fl, up / max(dn, 1)))
print("中位涨幅 %.2f%% | 均值 %.2f%% | 涨超9%%: %d | 跌超9%%: %d" % (
    statistics.median(vals), sum(vals) / len(vals),
    sum(1 for x in vals if x > 9), sum(1 for x in vals if x < -9)))
print("成交额合计: %.0f 亿" % (turn / 1e8))

print("\n=== 候选明细 ===")
for code in ['301178', '300983', '300746', '300314']:
    hist = cur.execute("""SELECT timestamp, open, close, high, low, volume FROM stock_1d_hfq_kdata
                          WHERE code=? ORDER BY timestamp DESC LIMIT 6""", (code,)).fetchall()
    if not hist:
        continue
    today = hist[0]
    vols = [h[5] for h in hist[1:]]
    avg5 = sum(vols) / len(vols) if vols else 0
    ch = (today[2] / hist[1][2] - 1) * 100 if len(hist) > 1 and hist[1][2] else 0
    ma5 = sum(h[2] for h in hist[:5]) / 5
    ma20 = cur.execute("""SELECT AVG(close) FROM (SELECT close FROM stock_1d_hfq_kdata
                          WHERE code=? ORDER BY timestamp DESC LIMIT 20)""", (code,)).fetchone()[0]
    print("%s | 收 %.2f (%+.2f%%) | 量比5日 %.2f | MA5 %.2f MA20 %.2f | 距MA20 %+.2f%%" % (
        code, today[2], ch, today[5] / avg5 if avg5 else 0, ma5, ma20, (today[2] / ma20 - 1) * 100))

print("\n=== 近5日 ===")
for code in ['301178', '300983']:
    hist = cur.execute("""SELECT timestamp, close FROM stock_1d_hfq_kdata
                          WHERE code=? ORDER BY timestamp DESC LIMIT 6""", (code,)).fetchall()
    s = " ".join("%s:%.2f" % (h[0][5:10], h[1]) for h in reversed(hist))
    print(code, s)

con.close()

try:
    import warnings; warnings.filterwarnings('ignore')
    import akshare as ak
    df = ak.stock_zh_index_spot_sina()
    want = {'sh000001': '上证', 'sz399001': '深成', 'sz399006': '创业板'}
    for _, r in df.iterrows():
        c = str(r['代码'])
        if c in want:
            print("%s %s 最新 %.2f 涨跌 %.2f%% 成交额 %.0f亿" % (
                want[c], c, float(r['最新价']), float(r['涨跌幅']), float(r['成交额']) / 1e8))
except Exception as e:
    print("指数快照失败:", e)
