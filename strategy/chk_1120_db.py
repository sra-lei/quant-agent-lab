import sqlite3, os, time
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
print('tables:', [r[0] for r in cur.execute("select name from sqlite_master where type='table'")])
for t in [r[0] for r in cur.execute("select name from sqlite_master where type='table'")]:
    try:
        n, mn, mx = cur.execute(f"select count(*), min(timestamp), max(timestamp) from {t}").fetchone()
        print(t, n, mn, mx)
    except Exception as e:
        print(t, 'ERR', e)
print('---per-day counts (last 6)---')
for d, c in cur.execute("select substr(timestamp,1,10) d, count(*) from stock_1d_hfq_kdata group by d order by d desc limit 6"):
    print(d, c)
print('---distinct stocks---')
print(cur.execute("select count(distinct entity_id) from stock_1d_hfq_kdata").fetchone())
con.close()
