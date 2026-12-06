import sqlite3, os
p = os.path.expanduser('~/zvt-home/trade_signals.db')
con = sqlite3.connect(p)
cur = con.cursor()
print([r[1] for r in cur.execute("PRAGMA table_info(daily_signals)")])
for r in cur.execute("select * from daily_signals where trade_date='2026-11-20'"):
    print(r)
print('total today', cur.execute("select count(*) from daily_signals where trade_date='2026-11-20'").fetchone())
con.close()
