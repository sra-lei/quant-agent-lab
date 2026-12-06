import sqlite3, os, statistics
home = os.path.expanduser('~')
db = os.path.join(home, 'zvt-home/data/em/em_stock_1d_hfq_kdata.db')
meta = os.path.join(home, 'zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(db); cur = con.cursor()
mc = sqlite3.connect(meta); mcur = mc.cursor()
print('industry tables:', mcur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall())
try:
    print('ind cols:', mcur.execute("PRAGMA table_info(stock_industry)").fetchall())
    print('ind sample:', mcur.execute("SELECT * FROM stock_industry LIMIT 3").fetchall())
except Exception as e:
    print('err', e)

def chg(d1, d2):
    cur.execute("""SELECT k.entity_id, k.close, p.close FROM stock_1d_hfq_kdata k
      JOIN stock_1d_hfq_kdata p ON p.entity_id=k.entity_id AND p.timestamp=?
      WHERE k.timestamp=?""", (d1+' 00:00:00', d2+' 00:00:00'))
    out = []
    for eid, c, pc in cur.fetchall():
        if pc and pc > 0:
            out.append((eid.split('_')[-1], (c/pc-1)*100))
    return out

today = chg('2026-11-26', '2026-11-27')
r5 = chg('2026-11-20', '2026-11-27')
ind = {}
for code, industry, tag in mcur.execute("SELECT code, industry, main_tag FROM stock_industry").fetchall():
    ind[code] = industry
agg = {}
for code, v in today:
    i = ind.get(code)
    if i: agg.setdefault(i, []).append(v)
rows = sorted(((i, statistics.median(v), len(v)) for i, v in agg.items() if len(v) >= 10), key=lambda x: -x[1])
print('sector today top8:', [(i, round(m,2), n) for i, m, n in rows[:8]])
print('sector today bottom5:', [(i, round(m,2), n) for i, m, n in rows[-5:]])
agg5 = {}
for code, v in r5:
    i = ind.get(code)
    if i: agg5.setdefault(i, []).append(v)
rows5 = sorted(((i, statistics.median(v)) for i, v in agg5.items() if len(v) >= 10), key=lambda x: -x[1])
print('sector 5d top5:', [(i, round(m,2)) for i, m in rows5[:5]])
for c in ['300783','600751']:
    print(c, 'sector:', ind.get(c))
con.close(); mc.close()
