import sqlite3, os, json
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db); cur = con.cursor()
for code in ['301313','301168','002452','300783','600751']:
    eid = ('stock_sh_' + code) if code.startswith('6') else ('stock_sz_' + code)
    cur.execute("SELECT substr(timestamp,1,10),open,high,low,close,volume FROM stock_1d_hfq_kdata WHERE entity_id=? AND timestamp>='2026-11-10' ORDER BY timestamp", (eid,))
    rows = cur.fetchall()
    print('==', code)
    prev = None
    for r in rows:
        chg = (r[4]/prev-1)*100 if prev else 0
        print(f'  {r[0]} O{r[1]:.2f} H{r[2]:.2f} L{r[3]:.2f} C{r[4]:.2f} chg{chg:+.2f}%')
        prev = r[4]
con.close()
print(open(os.path.expanduser('~/zvt-home/detail_20261127.json')).read()[:1500])
