import sqlite3, os, datetime

db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
cur.execute("SELECT max(timestamp), count(*), count(distinct entity_id) FROM stock_1d_hfq_kdata")
print("max_ts, rows, entities:", cur.fetchone())
cur.execute("SELECT timestamp, count(*) FROM stock_1d_hfq_kdata WHERE timestamp >= '2026-11-10' GROUP BY timestamp ORDER BY timestamp")
for r in cur.fetchall():
    print(r)
con.close()

mdb = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(mdb)
cur = con.cursor()
cur.execute("SELECT count(*), min(timestamp), max(timestamp) FROM stock")
print("meta:", cur.fetchone())
con.close()
