import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
print('exists:', os.path.exists(db), round(os.path.getsize(db)/1e6,1), 'MB')
con = sqlite3.connect(db)
cur = con.cursor()
print(cur.execute("select name from sqlite_master where type='table'").fetchall())
t = 'stock_1d_hfq_kdata'
mx = cur.execute(f"select max(timestamp) from {t}").fetchone()[0]
print('max ts:', mx)
print('last days:', cur.execute(f"select substr(timestamp,1,10) d, count(*) from {t} group by d order by d desc limit 6").fetchall())
print('total rows:', cur.execute(f"select count(*) from {t}").fetchone())
print('entities:', cur.execute(f"select count(distinct entity_id) from {t}").fetchone())
print('cols:', [r[1] for r in cur.execute(f"PRAGMA table_info({t})")])
con.close()
