import sqlite3, os, statistics, json
kdb = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect('file:%s?mode=ro' % kdb, uri=True)
cur = con.cursor()
def stats(day, prev):
    rows = cur.execute("""select a.close/b.close-1, a.turnover from stock_1d_hfq_kdata a
      join stock_1d_hfq_kdata b on a.entity_id=b.entity_id and b.timestamp=?
      where a.timestamp=?""", (prev+' 00:00:00', day+' 00:00:00')).fetchall()
    chg = [r[0] for r in rows if r[0] is not None]
    up = sum(1 for x in chg if x > 0); dn = sum(1 for x in chg if x < 0)
    return dict(n=len(chg), up=up, dn=dn, flat=len(chg)-up-dn,
                med=round(statistics.median(chg)*100, 2),
                to=round(sum(r[1] or 0 for r in rows)/1e8))
print('TODAY 11-26', stats('2026-11-26', '2026-11-25'))
print('PREV  11-25', stats('2026-11-25', '2026-11-24'))
for d in ('2026-11-25', '2026-11-26'):
    print(d, cur.execute("select open,high,low,close,volume,turnover from stock_1d_hfq_kdata where entity_id='stock_sz_301265' and timestamp like ?", (d+'%',)).fetchone())
print(cur.execute("select max(timestamp), count(*) from stock_1d_hfq_kdata").fetchone())
con.close()
ctx = json.load(open(os.path.expanduser('~/zvt-home/ctx_1126.json')))
print('INDEX', json.dumps(ctx['index'], ensure_ascii=False))
