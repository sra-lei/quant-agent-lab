import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
cur.execute("SELECT max(timestamp), count(*) FROM stock_1d_hfq_kdata")
print('max_ts/total:', cur.fetchone())
cur.execute("SELECT timestamp, count(*) FROM stock_1d_hfq_kdata WHERE timestamp >= '2026-11-20' GROUP BY timestamp ORDER BY timestamp")
for r in cur.fetchall():
    print(r)
cur.execute("SELECT count(distinct entity_id) FROM stock_1d_hfq_kdata")
print('entities:', cur.fetchone()[0])
con.close()
