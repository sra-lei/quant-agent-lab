import sqlite3, os, json, glob
HOME=os.path.expanduser('~')
con=sqlite3.connect(f'{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
q="""select code, substr(timestamp,1,10) d, open, high, low, close, volume from stock_1d_hfq_kdata
 where code in ('002533','603170','000729','300783','601088','002983','002226')
 and timestamp between '2026-11-20' and '2026-11-27 23:59:59' order by code, d"""
cur=con.execute(q)
rows=cur.fetchall()
for r in rows: print(r)
con.close()
print('--- detail json files')
for p in sorted(glob.glob(f'{HOME}/zvt-home/detail_2026*.json'))[-6:]:
    d=json.load(open(p))
    print(p, type(d), (len(d) if hasattr(d,'__len__') else ''))
    s=json.dumps(d, ensure_ascii=False)[:600]
    print('  ', s)
