import sqlite3, os, statistics
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True); cur = con.cursor()
for base in ['2026-11-24','2026-11-25','2026-11-26']:
    a = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?",(base+' 00:00:00',)).fetchall())
    b = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?",('2026-11-30 00:00:00',)).fetchall())
    v=[(b[k]/a[k]-1)*100 for k in b if k in a and a[k]>0 and b[k]>0]
    print(base,'->11-30 中位 %+.2f%% 均值 %+.2f%%' % (statistics.median(v), sum(v)/len(v)))
con.close()
