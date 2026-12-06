import sqlite3, os, statistics
meta = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
kdb = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
m = sqlite3.connect(meta)
print(m.execute("select sql from sqlite_master where name='stock_industry'").fetchone()[0])
cols = [r[1] for r in m.execute("PRAGMA table_info(stock_industry)").fetchall()]
print(cols)
rows = m.execute("select * from stock_industry limit 3").fetchall()
print(rows)
m.close()
