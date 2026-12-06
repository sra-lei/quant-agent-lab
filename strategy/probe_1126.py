import sqlite3, os
base = os.path.expanduser('~/zvt-home/data/em')
db = os.path.join(base, 'em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
print('MAX ts:', cur.execute("select max(timestamp) from stock_1d_hfq_kdata").fetchone())
for d in ['2026-11-24','2026-11-25','2026-11-26']:
    n = cur.execute("select count(*), count(distinct entity_id) from stock_1d_hfq_kdata where timestamp like ?", (d+'%',)).fetchone()
    print(d, 'rows/entities:', n)
print('total:', cur.execute("select count(*) from stock_1d_hfq_kdata").fetchone())
print('last 5 dates:', cur.execute("select substr(timestamp,1,10) d, count(*) from stock_1d_hfq_kdata group by d order by d desc limit 5").fetchall())
con.close()

meta = sqlite3.connect(os.path.join(base, 'em_stock_meta.db'))
c = meta.cursor()
print('meta stock count:', c.execute("select count(*) from stock").fetchone())
meta.close()
