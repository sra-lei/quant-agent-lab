import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db); cur = con.cursor()
cur.execute("SELECT DISTINCT entity_id FROM stock_1d_hfq_kdata LIMIT 5")
print(cur.fetchall())
cur.execute("SELECT timestamp,close,open,high,low,turnover FROM stock_1d_hfq_kdata WHERE entity_id LIKE '%600519%' AND timestamp>='2026-11-25' ORDER BY timestamp")
for r in cur.fetchall(): print(r)
con.close()
