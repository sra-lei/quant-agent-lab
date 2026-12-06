#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-12-03 盘后市场/板块/候选跟踪（纯 stdlib，数据取 hfq 库，涨跌幅口径与 raw 一致）"""
import os, sqlite3, statistics, json
from collections import defaultdict

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True); cur = con.cursor()

dates = [r[0][:10] for r in cur.execute(
    "SELECT DISTINCT timestamp FROM stock_1d_hfq_kdata WHERE timestamp>='2026-09-01' ORDER BY timestamp")]
latest, prev = dates[-1], dates[-2]
print("LATEST", latest, "PREV", prev)

def day(i):
    d = dates[i]
    return dict(cur.execute("SELECT code, close FROM stock_1d_hfq_kdata WHERE timestamp=?", (d+' 00:00:00',)))

T, P = day(-1), day(-2)
chg = {c: (T[c]/P[c]-1)*100 for c in T if c in P and P[c] > 0}
vals = sorted(chg.values())
turn_t = cur.execute("SELECT SUM(turnover) FROM stock_1d_hfq_kdata WHERE timestamp=?", (latest+' 00:00:00',)).fetchone()[0]
turn_p = cur.execute("SELECT SUM(turnover) FROM stock_1d_hfq_kdata WHERE timestamp=?", (prev+' 00:00:00',)).fetchone()[0]
up = sum(1 for v in vals if v > 0); dn = sum(1 for v in vals if v < 0)
print("== 全市场 ==")
print(f"有效 {len(vals)} | 涨 {up} / 跌 {dn} / 平 {len(vals)-up-dn} | 涨跌比 {up/max(dn,1):.2f}")
print(f"中位 {statistics.median(vals):+.2f}% | 均 {sum(vals)/len(vals):+.2f}% | p10 {vals[len(vals)//10]:+.2f}% p90 {vals[9*len(vals)//10]:+.2f}%")
print(f"涨停近似(>9%) {sum(1 for v in vals if v>9)} | 跌停近似(<-9%) {sum(1 for v in vals if v<-9)} | 涨超5% {sum(1 for v in vals if v>5)} | 跌超5% {sum(1 for v in vals if v<-5)}")
print(f"成交额 {turn_t/1e8:.0f}亿 (前日 {turn_p/1e8:.0f}亿, {(turn_t/turn_p-1)*100:+.1f}%)")
print(f"5日均成交 {sum(cur.execute('SELECT SUM(turnover) FROM stock_1d_hfq_kdata WHERE timestamp=?', (d+' 00:00:00',)).fetchone()[0] or 0 for d in dates[-5:])/5/1e8:.0f}亿")

# MA 站上率
ma20_ok = ma5_ok = cnt = 0
for code in T:
    rows = [r[0] for r in cur.execute("SELECT close FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 20", (code,))]
    if len(rows) < 20: continue
    cnt += 1
    if T[code] > sum(rows)/20: ma20_ok += 1
    if T[code] > sum(rows[:5])/5: ma5_ok += 1
print(f"站上 MA20 {ma20_ok/cnt*100:.1f}% | 站上 MA5 {ma5_ok/cnt*100:.1f}% (n={cnt})")

# 板块（申万一级：stock_industry）
m = sqlite3.connect(f'file:{META}?mode=ro', uri=True)
ind = {r[0]: r[1] for r in m.execute("SELECT code, industry FROM stock_industry") if r[1]}
m.close()

win = {'r1': 1, 'r5': 5, 'r20': 20}
sec = defaultdict(lambda: defaultdict(list))
for code, v in chg.items():
    i = ind.get(code)
    if not i: continue
    sec[i]['r1'].append(v)
    for k, n in (('r5', 5), ('r20', 20)):
        if len(dates) > n and code in T:
            old = cur.execute("SELECT close FROM stock_1d_hfq_kdata WHERE code=? AND timestamp=?", (code, dates[-1-n]+' 00:00:00')).fetchone()
            if old and old[0] > 0:
                sec[i][k].append((T[code]/old[0]-1)*100)
res = []
for i, d in sec.items():
    if len(d['r1']) >= 8:
        res.append((i, len(d['r1']), statistics.median(d['r1']), statistics.median(d['r5']) if d['r5'] else None,
                    statistics.median(d['r20']) if d['r20'] else None))
res.sort(key=lambda x: -x[2])
print("\n== 申万一级 单日中位 TOP8 ==")
for i, n, r1, r5, r20 in res[:8]:
    print(f"{i:8s} n={n:4d} 1日{r1:+6.2f}% 5日{r5:+6.2f}% 20日{r20:+6.2f}%")
print("== BOTTOM5 ==")
for i, n, r1, r5, r20 in res[-5:]:
    print(f"{i:8s} n={n:4d} 1日{r1:+6.2f}% 5日{r5:+6.2f}% 20日{r20:+6.2f}%")
print(f"行业 5日为正 {(sum(1 for x in res if x[3] and x[3]>0))}/{len(res)}")

json.dump([{'ind': i, 'n': n, 'r1': r1, 'r5': r5, 'r20': r20} for i, n, r1, r5, r20 in res],
          open(os.path.expanduser('~/zvt-home/sec_20261203.json'), 'w'), ensure_ascii=False)

# 候选跟踪（12-02 报告 4 只）
print("\n== 12-02 候选跟踪 ==")
track = [('301119', '正强股份', 24.41), ('301337', '亚华电子', 22.42), ('300380', '安硕信息', 23.94), ('300377', '赢时胜', 13.16)]
out = []
for code, name, buy in track:
    row = cur.execute("SELECT open,high,low,close FROM stock_1d_hfq_kdata WHERE code=? AND timestamp=?", (code, latest+' 00:00:00')).fetchone()
    pv = P.get(code)
    if not row: print(f"{code} {name}: 无当日数据"); continue
    o, h, l, c = row
    dist = (c/buy-1)*100
    st = '失效(>10%)' if dist > 10 else ('破位(收盘<买点)' if c < buy else ('未成交(盘中未触买点)' if l > buy else '成交'))
    print(f"{code} {name}: 买点{buy:.2f} 今开{o:.2f} 低{l:.2f} 收{c:.2f} 距买点{dist:+.2f}% 当日{(c/pv-1)*100 if pv else 0:+.2f}% → {st}")
    out.append({'code': code, 'name': name, 'buy': buy, 'close': round(c, 2), 'low': round(l, 2), 'dist': round(dist, 2), 'status': st})
json.dump(out, open(os.path.expanduser('~/zvt-home/track_20261203.json'), 'w'), ensure_ascii=False)
con.close()
