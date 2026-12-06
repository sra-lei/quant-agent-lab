import os, sqlite3
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
cur = con.cursor()
print(cur.execute("SELECT MAX(timestamp), COUNT(*), COUNT(DISTINCT code) FROM stock_1d_hfq_kdata").fetchone())
for r in cur.execute("SELECT timestamp, COUNT(*) FROM stock_1d_hfq_kdata WHERE timestamp>='2026-11-18' GROUP BY timestamp ORDER BY timestamp"):
    print(r)
