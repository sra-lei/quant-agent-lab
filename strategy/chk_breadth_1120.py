import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
D = '2026-11-20'
rows = cur.execute("select entity_id, substr(timestamp,1,10), close from stock_1d_hfq_kdata where substr(timestamp,1,10)>='2026-10-20' order by entity_id, timestamp").fetchall()
from collections import defaultdict
s = defaultdict(list)
for eid, d, c in rows:
    s[eid].append((d, c))
above20 = below20 = 0
above5 = 0
n = 0
for eid, v in s.items():
    if len(v) < 20 or v[-1][0] != D:
        continue
    n += 1
    cl = [x[1] for x in v]
    ma20 = sum(cl[-20:]) / 20
    ma5 = sum(cl[-5:]) / 5
    if cl[-1] > ma20: above20 += 1
    else: below20 += 1
    if cl[-1] > ma5: above5 += 1
print('universe', n, 'above MA20', above20, round(above20/n*100, 1), '% | below MA20', below20, '| above MA5', above5, round(above5/n*100,1), '%')
con.close()
