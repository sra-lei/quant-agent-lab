import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
print('size', os.path.getsize(db))
con = sqlite3.connect(db, timeout=30)
cur = con.cursor()
print(cur.execute("select name from sqlite_master where type='table'").fetchall())
print(cur.execute("select max(timestamp), count(*) from stock_1d_hfq_kdata").fetchone())
for d in cur.execute("select timestamp, count(*) from stock_1d_hfq_kdata where timestamp >= '2026-11-18 00:00:00' group by timestamp order by timestamp").fetchall():
    print(d)
print('distinct entities', cur.execute("select count(distinct entity_id) from stock_1d_hfq_kdata").fetchone())
con.close()
