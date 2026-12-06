import sqlite3, os
HOME=os.path.expanduser('~')
s=sqlite3.connect(f'{HOME}/zvt-home/trade_signals.db')
rows=list(s.execute("select trade_date, count(*) from daily_signals group by trade_date order by trade_date"))
print('dates n=',len(rows))
print(rows[:8], '...', rows[-8:])
print('total rows', sum(r[1] for r in rows))
print('cols sample', s.execute("select * from daily_signals limit 1").fetchone())
s.close()
