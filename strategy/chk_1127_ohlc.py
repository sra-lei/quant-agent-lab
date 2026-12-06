import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
d = '2026-11-27 00:00:00'
cur.execute("SELECT count(*) FROM stock_1d_hfq_kdata WHERE timestamp=?", (d,))
print('rows:', cur.fetchone()[0])
# OHLC validity
cur.execute("""SELECT count(*) FROM stock_1d_hfq_kdata WHERE timestamp=? AND
 (open<=0 OR high<=0 OR low<=0 OR close<=0 OR high<low OR high<open OR high<close OR low>open OR low>close)""", (d,))
print('ohlc_bad:', cur.fetchone()[0])
cur.execute("SELECT count(*) FROM stock_1d_hfq_kdata WHERE timestamp=? AND volume=0", (d,))
print('vol_zero:', cur.fetchone()[0])
# breadth vs prev close
cur.execute("""
SELECT p.entity_id, k.close, p.close FROM stock_1d_hfq_kdata k
JOIN stock_1d_hfq_kdata p ON p.entity_id=k.entity_id AND p.timestamp='2026-11-26 00:00:00'
WHERE k.timestamp=?
""", (d,))
rows = cur.fetchall()
up = sum(1 for _,c,pc in rows if c>pc); dn = sum(1 for _,c,pc in rows if c<pc); fl = len(rows)-up-dn
chg = sorted((c/pc-1)*100 for _,c,pc in rows if pc>0)
med = chg[len(chg)//2]
print(f'breadth up={up} down={dn} flat={fl} median={med:.2f}%')
print(f'top={chg[-1]:.2f}% bottom={chg[0]:.2f}%')
# turnover sum
cur.execute("SELECT sum(turnover) FROM stock_1d_hfq_kdata WHERE timestamp=?", (d,))
print('turnover_yi:', round(cur.fetchone()[0]/1e8,1))
cur.execute("SELECT sum(turnover) FROM stock_1d_hfq_kdata WHERE timestamp='2026-11-26 00:00:00'")
print('prev_turnover_yi:', round(cur.fetchone()[0]/1e8,1))
con.close()
