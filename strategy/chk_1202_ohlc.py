import sqlite3, os
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
t='stock_1d_hfq_kdata'
print('max ts:', cur.execute(f"select max(timestamp) from {t}").fetchone()[0])
print('today rows:', cur.execute(f"select count(*) from {t} where timestamp like '2026-12-02%'").fetchone()[0])
bad = cur.execute(f"""select count(*) from {t} where timestamp like '2026-12-02%' and (
  high < low or close > high+0.0001 or close < low-0.0001 or open > high+0.0001 or open < low-0.0001
  or close <= 0 or volume < 0 or turnover < 0)""").fetchone()[0]
print('OHLC bad:', bad)
print('zero volume:', cur.execute(f"select count(*) from {t} where timestamp like '2026-12-02%' and volume=0").fetchone()[0])
con.close()
