import sqlite3, os
db = os.path.expanduser('~/zvt-home/trade_signals.db')
con = sqlite3.connect(db); cur = con.cursor()
codes = ('301119','301337','300380','300377')
for c in codes:
    rows = cur.execute("select trade_date,strength,current_price,signal_source from daily_signals where stock_code=? order by trade_date desc limit 6", (c,)).fetchall()
    print(c, rows)
print('--- 12-01 signals count:', cur.execute("select count(*) from daily_signals where trade_date='2026-12-01'").fetchone())
print('--- 12-01 codes:', [r[0] for r in cur.execute("select stock_code from daily_signals where trade_date='2026-12-01' order by strength desc")])
print('--- last 8 dates:', cur.execute("select trade_date,count(*) from daily_signals group by trade_date order by trade_date desc limit 8").fetchall())
con.close()
