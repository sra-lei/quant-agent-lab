import sqlite3, os, statistics
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True); cur = con.cursor()
pool = {'002124':('天邦食品',2.07),'300783':('三只松鼠',16.44),'600751':('海航科技',2.54),
        '301265':('华新科技',22.40),'601088':('中国神华',49.80),'600519':('贵州茅台',1420.0)}
print('code name   r1     r3     r5     r10    r20   20H   距20H  60H   距60H  MA60上方')
for code,(nm,buy) in pool.items():
    h = cur.execute("SELECT timestamp,close,high,low FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 61",(code,)).fetchall()
    if len(h)<61: print(code,'不足60日',len(h)); continue
    c = h[0][1]; cl=[x[1] for x in h]
    def r(n): return (c/cl[min(n,len(cl)-1)]-1)*100 if cl[min(n,len(cl)-1)] else 0
    h20 = max(x[2] for x in h[:20]); h60 = max(x[2] for x in h[:60])
    ma60 = sum(cl[:60])/60
    print("%s %-5s %+6.2f %+6.2f %+6.2f %+6.2f %+6.2f %7.2f %+6.2f %7.2f %+6.2f %s" % (
        code,nm,r(1),r(3),r(5),r(10),r(20),h20,(c/h20-1)*100,h60,(c/h60-1)*100,'是' if c>ma60 else '否'))
# 市场结构补充：MA60 站上率、近20日新高数
dates=[x[0][:10] for x in cur.execute("SELECT DISTINCT timestamp FROM stock_1d_hfq_kdata WHERE timestamp>='2026-08-20' ORDER BY timestamp")]
win=[d+' 00:00:00' for d in dates[-60:]]
import collections
hist=collections.defaultdict(list)
for d in win:
    for code,cl_ in cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?",(d,)).fetchall():
        hist[code].append(cl_)
last={x[0]:x[1] for x in cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp=?",(dates[-1]+' 00:00:00',)).fetchall()}
n60=sum(1 for c,s in hist.items() if len(s)>=60 and last.get(c,0)>sum(s[-60:])/60)
print("站上MA60: %d/%d = %.1f%%" % (n60,len(hist),n60/len(hist)*100))
con.close()
