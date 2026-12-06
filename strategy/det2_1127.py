import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db); cur = con.cursor()
for code in ['300783','600751','301313','301168','002452']:
    eid = ('stock_sh_' + code) if code.startswith('6') else ('stock_sz_' + code)
    rows = cur.execute("SELECT substr(timestamp,1,10),open,high,low,close,volume,turnover FROM stock_1d_hfq_kdata WHERE entity_id=? ORDER BY timestamp DESC LIMIT 61", (eid,)).fetchall()[::-1]
    c = [r[4] for r in rows]; v = [r[5] for r in rows]
    t = rows[-1]
    ma = {n: sum(c[-n:])/n for n in (5,10,20,60)}
    p3 = (c[-1]/c[-4]-1)*100; p5 = (c[-1]/c[-6]-1)*100; p10 = (c[-1]/c[-11]-1)*100
    vr = v[-1]/(sum(v[-6:-1])/5)
    print(f"{code}: C{c[-1]:.2f} O{t[1]:.2f} H{t[2]:.2f} L{t[3]:.2f} turn={t[6]/1e8:.2f}yi vr={vr:.2f} MA5={ma[5]:.2f} MA10={ma[10]:.2f} MA20={ma[20]:.2f} MA60={ma[60]:.2f} bull={ma[5]>ma[10]>ma[20]} p3={p3:+.2f}% p5={p5:+.2f}% p10={p10:+.2f}%")
con.close()
