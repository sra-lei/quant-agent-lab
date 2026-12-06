import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db, timeout=30)
c = con.cursor()
TS='2026-11-25 00:00:00'
n, bad_ohlc, bad_price, zero_vol = c.execute("""
 select count(*),
   sum(case when high < max(open,close) or low > min(open,close) or low<=0 then 1 else 0 end),
   sum(case when close<=0 then 1 else 0 end),
   sum(case when volume=0 then 1 else 0 end)
 from stock_1d_hfq_kdata where timestamp=?""", (TS,)).fetchone()
print('今日行数/OHLC异常/价格异常/零量:', n, bad_ohlc, bad_price, zero_vol)
rows = c.execute("""select a.code, a.close, b.close from stock_1d_hfq_kdata a join stock_1d_hfq_kdata b
 on a.entity_id=b.entity_id and b.timestamp='2026-11-24 00:00:00' where a.timestamp=?""", (TS,)).fetchall()
ups = sum(1 for _,x,y in rows if x>y); downs=sum(1 for _,x,y in rows if x<y); flat=sum(1 for _,x,y in rows if x==y)
import statistics
chg=[x/y-1 for _,x,y in rows if y>0]
print('涨/跌/平:', ups, downs, flat, '中位涨幅 %.2f%%' % (statistics.median(chg)*100))
con.close()
