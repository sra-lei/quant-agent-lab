import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
c = con.cursor()
print('tables:', [r[0] for r in c.execute("select name from sqlite_master where type='table'")])
tbl = 'stock_1d_hfq_kdata'
print('max ts:', c.execute(f"select max(timestamp) from {tbl}").fetchone())
print('rows on max:', c.execute(f"select count(distinct entity_id), count(*) from {tbl} where timestamp like '2026-11-17%'").fetchone())
for d in ['2026-11-13','2026-11-14','2026-11-17','2026-11-18']:
    print(d, c.execute(f"select count(*) from {tbl} where timestamp like ?", (d+'%',)).fetchone())
# last 6 trading days
for row in c.execute(f"select substr(timestamp,1,10) d, count(distinct entity_id) n from {tbl} where timestamp>='2026-10-28' group by d order by d desc limit 8"):
    print('day', row)
con.close()
