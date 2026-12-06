import os, sqlite3
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(DB)
TS = '2026-11-17 00:00:00'
print("今日条数:", con.execute("SELECT count(*) FROM stock_1d_hfq_kdata WHERE timestamp=?", (TS,)).fetchone()[0])
bad = con.execute("""SELECT count(*) FROM stock_1d_hfq_kdata WHERE timestamp=?
                     AND (high < low OR close > high*1.001 OR close < low*0.999
                          OR open > high*1.001 OR open < low*0.999 OR close <= 0)""", (TS,)).fetchone()[0]
print("OHLC 异常:", bad)
zero = con.execute("SELECT count(*) FROM stock_1d_hfq_kdata WHERE timestamp=? AND volume<=0", (TS,)).fetchone()[0]
print("零成交:", zero)
for code in ['301178', '300983', '300746', '300314']:
    r = con.execute("""SELECT open, high, low, close, volume, turnover FROM stock_1d_hfq_kdata
                       WHERE code=? AND timestamp=?""", (code, TS)).fetchone()
    print(code, r)
print("缺 11-17 的票:", con.execute("""SELECT count(DISTINCT entity_id) FROM stock_1d_hfq_kdata
      WHERE entity_id NOT IN (SELECT entity_id FROM stock_1d_hfq_kdata WHERE timestamp=?)""", (TS,)).fetchone()[0])
con.close()
