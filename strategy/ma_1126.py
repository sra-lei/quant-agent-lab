import os, sqlite3
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True); cur = con.cursor()
codes = [('601088','中国神华',49.80),('600519','贵州茅台',1420.0),('002226','江南化工',4.92),
         ('603170','宝立食品',13.04),('000729','燕京啤酒',11.30),('600258','首旅酒店',12.53)]
for code, nm, buy in codes:
    rows = cur.execute("SELECT timestamp,close,high,low,volume FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 65",(code,)).fetchall()
    cl = [r[1] for r in rows]
    ma = lambda n: sum(cl[:n])/n
    r3 = (cl[0]/cl[3]-1)*100
    r5 = (cl[0]/cl[5]-1)*100
    print("%s %-5s close %.2f | MA5 %.2f MA10 %.2f MA20 %.2f MA60 %.2f | >MA5 %s >MA20 %s MA5>MA10 %s | 3日 %+.2f%% 5日 %+.2f%% | 距买点 %+.2f%% | vol %d 前5均 %d" % (
        code, nm, cl[0], ma(5), ma(10), ma(20), ma(60),
        'Y' if cl[0]>ma(5) else 'N', 'Y' if cl[0]>ma(20) else 'N', 'Y' if ma(5)>ma(10) else 'N',
        r3, r5, (cl[0]/buy-1)*100, rows[0][4], sum(r[4] for r in rows[1:6])/5))
con.close()
