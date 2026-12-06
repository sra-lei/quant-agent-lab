import sqlite3
db = "/home/ubuntu/zvt-home/data/em/em_stock_1d_hfq_kdata.db"
con = sqlite3.connect(db)
c = con.cursor()
c.execute("SELECT max(timestamp), count(distinct entity_id) FROM stock_1d_hfq_kdata")
print("max_ts, entities:", c.fetchone())
c.execute("SELECT substr(timestamp,1,10) d, count(*) FROM stock_1d_hfq_kdata WHERE timestamp >= '2026-11-14 00:00:00' GROUP BY d ORDER BY d")
for r in c.fetchall():
    print(r)
con.close()
