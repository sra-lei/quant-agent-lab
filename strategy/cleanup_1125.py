import os, sqlite3
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/erm_1125.log'
try:
    sz = os.path.getsize(p); os.remove(p); print('removed log %.1f MB' % (sz/1e6))
except Exception as e:
    print('log rm err', e)
con = sqlite3.connect(os.path.expanduser('~/zvt-home/trade_signals.db'))
for r in con.execute("select trade_date, stock_code, stock_name, strength, current_price, main_tag from daily_signals where trade_date='2026-11-25' order by strength desc").fetchall():
    print(r)
con.close()
