import sqlite3, os, statistics
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
q = """select a.entity_id, a.close, b.close from stock_1d_hfq_kdata a join stock_1d_hfq_kdata b
 on a.entity_id=b.entity_id and substr(b.timestamp,1,10)='2026-11-19'
 where substr(a.timestamp,1,10)='2026-11-20' and b.close>0"""
rows = cur.execute(q).fetchall()
pcts = [(r[0], r[1]/r[2]-1) for r in rows]
pcts_sorted = sorted(pcts, key=lambda x: x[1])
n = len(pcts)
up = sum(1 for _, p in pcts if p > 0.0005)
dn = sum(1 for _, p in pcts if p < -0.0005)
print('n', n, 'up', up, 'down', dn, 'flat', n-up-dn)
print('median pct', round(statistics.median([p for _, p in pcts])*100, 2))
print('mean pct', round(statistics.mean([p for _, p in pcts])*100, 2))
print('pct<-5%:', sum(1 for _, p in pcts if p < -0.05), ' pct>5%:', sum(1 for _, p in pcts if p > 0.05))
print('deciles', [round(pcts_sorted[int(n*i/10)][1]*100, 2) for i in range(10)])
# board split
def board(eid):
    c = eid.split('_')[-1]
    if c.startswith('30'): return 'GEM'
    if c.startswith('60'): return 'SH-main'
    if c.startswith('00'): return 'SZ-main'
    return 'other'
from collections import defaultdict
agg = defaultdict(list)
for eid, p in pcts: agg[board(eid)].append(p)
for k, v in agg.items(): print(k, len(v), 'median', round(statistics.median(v)*100,2), 'up', sum(1 for p in v if p>0.0005))
con.close()
