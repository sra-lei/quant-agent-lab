import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
d = '2026-11-20'
rows = cur.execute("select entity_id, open, high, low, close, volume, turnover from stock_1d_hfq_kdata where substr(timestamp,1,10)=?", (d,)).fetchall()
print('rows', len(rows))
bad = [r for r in rows if not (r[3] <= r[1] <= r[2] and r[3] <= r[4] <= r[2]) or r[3] <= 0]
print('ohlc_bad', len(bad), bad[:5])
zero_vol = [r for r in rows if (r[5] or 0) == 0]
print('zero_volume(停牌)', len(zero_vol), [r[0] for r in zero_vol[:10]])
tot = sum(r[6] or 0 for r in rows)
print('total_turnover_yi', round(tot/1e8, 1))
# prev day compare
prev = dict(cur.execute("select entity_id, close from stock_1d_hfq_kdata where substr(timestamp,1,10)='2026-11-19'").fetchall())
up = sum(1 for r in rows if r[0] in prev and prev[r[0]] and r[4] > prev[r[0]])
dn = sum(1 for r in rows if r[0] in prev and prev[r[0]] and r[4] < prev[r[0]])
print('up', up, 'down', dn, 'flat', len(rows)-up-dn)
con.close()
