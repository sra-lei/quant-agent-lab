import sqlite3, os
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True); cur = con.cursor()
m = sqlite3.connect(f'file:{META}?mode=ro', uri=True); mc = m.cursor()
print('meta tables:', [r[0] for r in mc.execute("select name from sqlite_master where type='table'")])
codes = [r[0] for r in cur.execute("select distinct code from stock_1d_hfq_kdata where timestamp='2026-12-02 00:00:00'")]
print('12-02 codes:', len(codes))
pref = {}
for c in codes:
    p = c[:2]
    pref[p] = pref.get(p, 0) + 1
print('prefix dist:', dict(sorted(pref.items(), key=lambda x: -x[1])[:12]))
names = {}
for tbl in ('stock',):
    try:
        for r in mc.execute(f"select code,name from {tbl}"):
            names[r[0]] = r[1]
    except Exception as e:
        print('name tbl err', e)
print('names loaded', len(names))
uni = [c for c in codes if c[:2] in ('60','00','30') and 'ST' not in (names.get(c) or '').upper()]
print('universe (60/00/30, non-ST):', len(uni))
print('ST count in 60/00/30:', sum(1 for c in codes if c[:2] in ('60','00','30') and 'ST' in (names.get(c) or '').upper()))
con.close(); m.close()
