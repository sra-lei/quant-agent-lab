import sqlite3, os

for db, tbl in [("em_stock_1d_kdata.db", "stock_1d_kdata"),
                ("em_stock_1d_hfq_kdata.db", "stock_1d_hfq_kdata")]:
    p = os.path.expanduser("~/zvt-home/data/em/" + db)
    con = sqlite3.connect(p)
    cur = con.cursor()
    cur.execute(f"SELECT max(timestamp), count(distinct entity_id) FROM {tbl}")
    print(tbl, cur.fetchone())
    cur.execute(f"SELECT count(*) FROM {tbl} WHERE timestamp LIKE '2026-12-04%'")
    print("  12-04 rows:", cur.fetchone()[0])
    cur.execute(f"SELECT count(*) FROM {tbl} WHERE timestamp LIKE '2026-12-03%'")
    print("  12-03 rows:", cur.fetchone()[0])
    con.close()

# one sanity stock
con = sqlite3.connect(os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db"))
cur = con.cursor()
cur.execute("SELECT id, entity_id, timestamp, open, high, low, close, volume FROM stock_1d_kdata WHERE entity_id LIKE '%600519%' ORDER BY timestamp DESC LIMIT 4")
for r in cur.fetchall():
    print(r)
con.close()
