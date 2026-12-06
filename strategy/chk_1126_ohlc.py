import sqlite3, os
db = os.path.join(os.path.expanduser('~/zvt-home/data/em'), 'em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db); cur = con.cursor()
d = '2026-11-26'
rows = cur.execute("select entity_id,open,high,low,close,volume,turnover from stock_1d_hfq_kdata where timestamp like ?", (d+'%',)).fetchall()
print('rows', len(rows))
bad = [r for r in rows if not (r[3] <= min(r[1],r[4]) and r[3] <= r[2] and r[2] >= max(r[1],r[4]))]
print('OHLC bad', len(bad), bad[:5])
neg = [r for r in rows if min(r[1],r[2],r[3],r[4]) <= 0]
print('nonpos', len(neg), neg[:3])
zero = [r for r in rows if r[5] == 0]
print('zero volume', len(zero))
# breadth
import statistics
prev = {}
for eid, c in cur.execute("select entity_id, close from stock_1d_hfq_kdata where timestamp like '2026-11-25%'"):
    prev[eid] = c
chg = []
for r in rows:
    p = prev.get(r[0])
    if p:
        chg.append((r[0], r[4]/p - 1))
up = sum(1 for _,x in chg if x > 0); dn = sum(1 for _,x in chg if x < 0); fl = len(chg)-up-dn
print('breadth up/dn/flat:', up, dn, fl, 'median %.2f%%' % (statistics.median([x for _,x in chg])*100))
tot_turn = sum(r[6] or 0 for r in rows)
print('total turnover %.0f 亿' % (tot_turn/1e8))
con.close()
