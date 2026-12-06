import sqlite3, os, json
p = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(p)
cur = con.cursor()
cur.execute("select max(timestamp), count(distinct entity_id), count(*) from stock_1d_hfq_kdata")
mx, nent, nrow = cur.fetchone()
print("max_ts:", mx, "entities:", nent, "rows:", nrow)
cur.execute("select timestamp, count(*) from stock_1d_hfq_kdata group by timestamp order by timestamp desc limit 6")
for r in cur.fetchall():
    print(r)
con.close()
mp = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
c2 = sqlite3.connect(mp)
cur2 = c2.cursor()
cur2.execute("select name from sqlite_master where type='table'")
print("meta tables:", cur2.fetchall())
try:
    cur2.execute("select count(*) from stock")
    print("meta stock count:", cur2.fetchone())
except Exception as e:
    print("err", e)
c2.close()
