#!/usr/bin/env python3
import os, sqlite3
con = sqlite3.connect('file:' + os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db') + '?mode=ro', uri=True)
cur = con.cursor()
print("== 传媒/跟踪票 11-17 OHLC ==")
for code in ['600229','000892','002238','301178','300983','301479','002329','002062']:
    h = cur.execute("SELECT timestamp,open,high,low,close,volume FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 2", (code,)).fetchall()
    for r in h:
        print(code, r[0][:10], "O%.2f H%.2f L%.2f C%.2f V%.0f" % (r[1], r[2], r[3], r[4], r[5]))
print("\n== 11-17 涨幅前10 / 跌幅前10 ==")
prev = dict(cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp='2026-11-16 00:00:00'").fetchall())
rows = cur.execute("SELECT code,close FROM stock_1d_hfq_kdata WHERE timestamp='2026-11-17 00:00:00'").fetchall()
chg = [(c, (x/prev[c]-1)*100) for c, x in rows if c in prev and prev[c] > 0]
chg.sort(key=lambda z: -z[1])
meta = sqlite3.connect('file:' + os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db') + '?mode=ro', uri=True)
nm = dict(meta.execute("SELECT code,name FROM stock"))
ind = dict(meta.execute("SELECT code,industry FROM stock_industry"))
for c, r in chg[:10]:
    print("+ %s %-5s %+6.2f%% %s" % (c, nm.get(c,'?'), r, ind.get(c,'?')))
for c, r in chg[-10:]:
    print("- %s %-5s %+6.2f%% %s" % (c, nm.get(c,'?'), r, ind.get(c,'?')))
print("\n跌停/接近跌停(<-9.5%%):", sum(1 for _, r in chg if r < -9.5))
print("涨停/接近涨停(>9.5%%):", sum(1 for _, r in chg if r > 9.5))
