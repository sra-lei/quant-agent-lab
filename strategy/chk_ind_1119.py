import os, sqlite3
M = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(M)
print(con.execute("select sql from sqlite_master where name='stock_industry'").fetchone()[0])
print(con.execute("select count(*), count(distinct main_tag) from stock_industry").fetchone())
for r in con.execute("select * from stock_industry limit 3"):
    print(r)
print([r[0] for r in con.execute("select main_tag, count(*) c from stock_industry group by main_tag order by c desc limit 35").fetchall()])
con.close()
