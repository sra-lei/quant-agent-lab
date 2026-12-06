import sqlite3, os
base = os.path.expanduser('~/zvt-home/data/em')
for f, t in [('em_stock_1d_hfq_kdata.db','stock_1d_hfq_kdata'), ('em_stock_1d_kdata.db','stock_1d_kdata')]:
    p = os.path.join(base, f)
    con = sqlite3.connect(f'file:{p}?mode=ro', uri=True); cur = con.cursor()
    mt, cnt = cur.execute(f"SELECT max(timestamp), count(*) FROM {t}").fetchone()
    ne = cur.execute(f"SELECT count(DISTINCT entity_id) FROM {t}").fetchone()[0]
    dl = cur.execute(f"SELECT count(*) FROM {t} WHERE timestamp=?", (mt,)).fetchone()[0]
    print(f"{f} | max={mt} rows={cnt} entities={ne} lastday_rows={dl}")
    con.close()

con = sqlite3.connect(f'file:{base}/em_stock_1d_kdata.db?mode=ro', uri=True); cur = con.cursor()
print('recent:', [r[0] for r in cur.execute("SELECT DISTINCT timestamp FROM stock_1d_kdata WHERE timestamp>='2026-11-25' ORDER BY timestamp")])
# 双表一致性抽查：最近两日涨跌分布
import statistics
for tbl, dbf in [('stock_1d_hfq_kdata','em_stock_1d_hfq_kdata.db'), ('stock_1d_kdata','em_stock_1d_kdata.db')]:
    c2 = sqlite3.connect(f'file:{base}/{dbf}?mode=ro', uri=True)
    days = [r[0] for r in c2.execute("SELECT DISTINCT timestamp FROM "+tbl+" WHERE timestamp>='2026-11-28' ORDER BY timestamp")]
    for d in days[-2:]:
        cur_d = dict(c2.execute(f"SELECT code,close FROM {tbl} WHERE timestamp=?", (d,)))
        idx = days.index(d)
        if idx == 0: continue
        cur_p = dict(c2.execute(f"SELECT code,close FROM {tbl} WHERE timestamp=?", (days[idx-1],)))
        v = [(cur_d[k]/cur_p[k]-1)*100 for k in cur_d if k in cur_p and cur_p[k]>0 and cur_d[k]>0]
        print(tbl, d[:10], 'n=%d up=%d dn=%d med=%+.2f%%' % (len(v), sum(1 for x in v if x>0), sum(1 for x in v if x<0), statistics.median(v)))
    c2.close()
con.close()
