import sqlite3, os
p = os.path.expanduser('~/zvt-home/trade_signals.db')
con = sqlite3.connect('file:%s?mode=ro' % p, uri=True)
c = con.cursor()
print([r[1] for r in c.execute("pragma table_info(daily_signals)")])
for r in c.execute("select * from daily_signals where trade_date like '2026-11-2%' order by trade_date desc limit 12"):
    print(r)
con.close()
