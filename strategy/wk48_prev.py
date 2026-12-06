import os, sqlite3
HOME=os.path.expanduser('~')
con=sqlite3.connect(f'{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
for code,buy,sig in [('600301',43.03,'2026-11-20'),('601083',13.34,'2026-11-20'),('002452',9.34,'2026-11-20'),
                     ('301178',33.88,'2026-11-17'),('300983',34.55,'2026-11-17'),('600408',3.38,'2026-11-18')]:
    rows=list(con.execute("select substr(timestamp,1,10),close,low from stock_1d_hfq_kdata where code=? and timestamp>='2026-11-17' order by timestamp",(code,)))
    print(code,'buy',buy)
    print('  ', [(d,round(c,2),round(l,2)) for d,c,l in rows])
    fwd=[r for r in rows if r[0]>sig]
    fills=[r for r in fwd if r[2]<=buy*1.01]
    endc=rows[-1][1]
    if fills:
        fd=fills[0][0]
        after=[r for r in fwd if r[0]>=fd]
        ex=None
        for d,c,l in after:
            if c<buy: ex=(d,c); break
        print('   fill',fd,'exit',ex,'rule_ret',round((ex[1]/buy-1)*100,2) if ex else round((endc/buy-1)*100,2),
              'hold',round((endc/buy-1)*100,2))
    else:
        print('   no fill, end close',round(endc,2),'dist',round((endc/buy-1)*100,2))
con.close()
