import sqlite3, os, statistics
meta = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
kdb = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
m = sqlite3.connect(meta)
ind_map = dict(m.execute("select code, industry from stock_industry").fetchall())
m.close()
k = sqlite3.connect(kdb)
d0, d1 = '2026-11-25 00:00:00', '2026-11-24 00:00:00'
rows = k.execute("""select a.code, a.close/b.close-1, a.turnover from stock_1d_hfq_kdata a
 join stock_1d_hfq_kdata b on a.entity_id=b.entity_id and b.timestamp=?
 where a.timestamp=?""", (d1, d0)).fetchall()
agg = {}
for c, chg, to in rows:
    ind = ind_map.get(c)
    if not ind: continue
    agg.setdefault(ind, []).append(chg)
med = sorted(((statistics.median(v)*100, ind, len(v)) for ind, v in agg.items() if len(v) >= 5), reverse=True)
print('板块中位 top5:', [(i, round(x, 2), n) for x, i, n in med[:5]])
print('板块中位 bottom5:', [(i, round(x, 2), n) for x, i, n in med[-5:]])
for c in ('601088','600519'):
    ind = ind_map.get(c)
    if ind in agg:
        print(c, ind, '板块中位 %.2f%%' % (statistics.median(agg[ind])*100), 'n=%d' % len(agg[ind]))
print('成交额合计 %.0f 亿' % (sum(x[2] for x in rows)/1e8))
k.close()
