import sqlite3, os
p = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(p)
c = con.cursor()
print('max ts:', c.execute("select max(timestamp) from stock_1d_hfq_kdata").fetchone())
print('rows:', c.execute("select count(*) from stock_1d_hfq_kdata").fetchone())
print('entities:', c.execute("select count(distinct entity_id) from stock_1d_hfq_kdata").fetchone())
for r in c.execute("select timestamp, count(*) from stock_1d_hfq_kdata group by timestamp order by timestamp desc limit 6"):
    print(r)
con.close()
# index db
p2 = os.path.expanduser('~/zvt-home/data/em/em_index_1d_kdata.db')
con2 = sqlite3.connect(p2)
c2 = con2.cursor()
print('index max:', c2.execute("select max(timestamp) from index_1d_kdata").fetchone())
con2.close()
