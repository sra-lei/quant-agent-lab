import sqlite3, os, statistics
meta = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
kdb = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
m = sqlite3.connect(meta)
print([r[0] for r in m.execute("select name from sqlite_master where type='table'").fetchall()])
try:
    rows = m.execute("select code, name, industry from stock_industry where code in ('601088','600519')").fetchall()
    print('industry:', rows)
    ind_map = dict((c, i) for c, n, i in m.execute("select code, name, industry from stock_industry").fetchall())
except Exception as e:
    print('ind err', e); ind_map = {}
m.close()
k = sqlite3.connect(kdb)
d0, d1 = '2026-11-25 00:00:00', '2026-11-24 00:00:00'
rows = k.execute("""select a.code, a.close/b.close-1, a.turnover from stock_1d_hfq_kdata a
 join stock_1d_hfq_kdata b on a.entity_id=b.entity_id and b.timestamp=?
 where a.timestamp=?""", (d1, d0)).fetchall()
if ind_map:
    agg = {}
    for c, chg, to in rows:
        ind = ind_map.get(c)
        if not ind: continue
        agg.setdefault(ind, []).append(chg)
    med = sorted(((statistics.median(v), ind, len(v)) for ind, v in agg.items() if len(v) >= 5), reverse=True)
    print('今日板块中位涨幅 top5:', [(i, round(x*100, 2), n) for x, i, n in med[:5]])
    print('今日板块中位涨幅 bottom5:', [(i, round(x*100, 2), n) for x, i, n in med[-5:]])
    for ind in set(ind_map.get('601088','') + '|' + ind_map.get('600519','')):
        pass
    for c in ('601088','600519'):
        ind = ind_map.get(c)
        if ind in agg:
            print(c, ind, '板块中位 %.2f%%' % (statistics.median(agg[ind])*100), 'n=', len(agg[ind]))
amt = sum(x[2] for x in rows)
print('今日成交额合计 %.0f 亿' % (amt/1e8))
k.close()
