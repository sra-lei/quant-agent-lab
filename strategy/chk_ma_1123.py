import sqlite3, os
con = sqlite3.connect('file:' + os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db') + '?mode=ro', uri=True)
cur = con.cursor()
for code, nm in [('601083','锦江航运'),('600301','华锡有色'),('600258','首旅酒店'),('600312','平高电气'),('002452','长高电气')]:
    r = [x[0] for x in cur.execute("select close from stock_1d_hfq_kdata where code=? order by timestamp desc limit 20", (code,)).fetchall()]
    print(code, nm, "close", round(r[0],2), "MA5", round(sum(r[:5])/5,2), "MA10", round(sum(r[:10])/10,2), "MA20", round(sum(r[:20])/20,2), "5/20日高", round(max(r[:20]),2))
