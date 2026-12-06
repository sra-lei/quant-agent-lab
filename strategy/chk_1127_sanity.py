import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
for d, p in [('2026-11-27','2026-11-26'), ('2026-11-26','2026-11-25'), ('2026-11-25','2026-11-24')]:
    cur.execute("""SELECT k.entity_id, k.close, k.open, p.close FROM stock_1d_hfq_kdata k
    JOIN stock_1d_hfq_kdata p ON p.entity_id=k.entity_id AND p.timestamp=?
    WHERE k.timestamp=?""", (p+' 00:00:00', d+' 00:00:00'))
    rows = cur.fetchall()
    chg = sorted((c/pc-1)*100 for _,c,o,pc in rows if pc and pc>0)
    up = sum(1 for _,c,o,pc in rows if pc and c>pc); dn = sum(1 for _,c,o,pc in rows if pc and c<pc)
    gap = sorted((o/pc-1)*100 for _,c,o,pc in rows if pc and pc>0)
    print(f'{d}: n={len(rows)} up={up} dn={dn} med={chg[len(chg)//2]:.2f}% med_gap(open/prevclose)={gap[len(gap)//2]:.2f}%')
# check specific
for code in ['600519','000001','600036','601318','300750']:
    cur.execute("SELECT timestamp, close, turnover FROM stock_1d_hfq_kdata WHERE entity_id=? AND timestamp>='2026-11-24' ORDER BY timestamp", (code,))
    print(code, [(r[0][:10], round(r[1],2)) for r in cur.fetchall()])
con.close()
