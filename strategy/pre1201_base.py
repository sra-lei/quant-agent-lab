import sqlite3, os, json
from collections import defaultdict

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
print('kdb exists', os.path.exists(DB), os.path.getsize(DB) if os.path.exists(DB) else 0)

con = sqlite3.connect(DB)
cur = con.cursor()
cur.execute("select name from sqlite_master where type='table'")
print('tables', [r[0] for r in cur.fetchall()])
cur.execute("select min(timestamp), max(timestamp), count(*) from stock_1d_hfq_kdata")
print('range/count', cur.fetchone())
cur.execute("select timestamp, count(*) from stock_1d_hfq_kdata where timestamp >= '2026-11-20' group by timestamp order by timestamp desc limit 10")
for r in cur.fetchall():
    print('day', r)
con.close()
