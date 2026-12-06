import sqlite3, os, pandas as pd
HOME=os.path.expanduser('~')
KDB=f'{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db'
SDB=f'{HOME}/zvt-home/trade_signals.db'
con=sqlite3.connect(KDB)
cur=con.cursor()
print('KDB tables:', [r[0] for r in cur.execute("select name from sqlite_master where type='table'")])
print('max ts', cur.execute("select max(timestamp), min(timestamp), count(*) from stock_1d_hfq_kdata").fetchone())
print('last 8 days:')
for r in cur.execute("select substr(timestamp,1,10) d, count(*) n from stock_1d_hfq_kdata group by d order by d desc limit 8"):
    print(' ', r)
print('cols:', [r[1] for r in cur.execute("pragma table_info(stock_1d_hfq_kdata)")])
con.close()

s=sqlite3.connect(SDB)
sc=s.cursor()
print('\nSDB tables:', [r[0] for r in sc.execute("select name from sqlite_master where type='table'")])
print('daily_signals cols:', [r[1] for r in sc.execute("pragma table_info(daily_signals)")])
print('\nsignals by date (Nov):')
for r in sc.execute("select trade_date, count(*) from daily_signals where trade_date>='2026-11-01' group by trade_date order by trade_date"):
    print(' ', r)
s.close()
