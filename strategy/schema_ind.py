import sqlite3, os
m = sqlite3.connect(os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db'))
print([r[1] for r in m.execute("PRAGMA table_info(stock_industry)")])
for r in m.execute("select * from stock_industry limit 3"):
    print(r)
print(m.execute("select count(*) from stock_industry").fetchone())
