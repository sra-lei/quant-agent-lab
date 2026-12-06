import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
for eid in ['stock_sz_000001','stock_sh_600519','stock_sh_601318','stock_sz_300750','stock_sh_600036']:
    rows = cur.execute("select substr(timestamp,1,10), open, high, low, close, volume from stock_1d_hfq_kdata where entity_id=? order by timestamp desc limit 3", (eid,)).fetchall()
    print(eid, rows)
print('--- biggest movers today ---')
rows = cur.execute("""select a.entity_id, a.close/b.close-1 pct, a.close, b.close from stock_1d_hfq_kdata a join stock_1d_hfq_kdata b
 on a.entity_id=b.entity_id and substr(b.timestamp,1,10)='2026-11-19' where substr(a.timestamp,1,10)='2026-11-20' order by pct desc limit 5""").fetchall()
for r in rows: print('UP', r[0], round(r[1]*100,2), r[2], r[3])
rows = cur.execute("""select a.entity_id, a.close/b.close-1 pct, a.close, b.close from stock_1d_hfq_kdata a join stock_1d_hfq_kdata b
 on a.entity_id=b.entity_id and substr(b.timestamp,1,10)='2026-11-19' where substr(a.timestamp,1,10)='2026-11-20' order by pct asc limit 5""").fetchall()
for r in rows: print('DN', r[0], round(r[1]*100,2), r[2], r[3])
con.close()
