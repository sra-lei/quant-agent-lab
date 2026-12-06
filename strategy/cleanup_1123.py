import os, sqlite3
L = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1123.log'
if os.path.exists(L):
    print("removing", round(os.path.getsize(L)/1e9, 2), "GB")
    os.remove(L)
print("log exists:", os.path.exists(L))

db = os.path.expanduser('~/zvt-home/trade_signals.db')
con = sqlite3.connect(db)
rows = con.execute("""select stock_code, stock_name, strength, current_price, main_tag, signal_source
                      from daily_signals where trade_date='2026-11-23' and signal_type='日线二买'
                      order by strength desc""").fetchall()
print("库内当日信号:", len(rows))
for r in rows:
    print(" ", r)
con.close()
import shutil
print("disk free GB:", round(shutil.disk_usage('/home/ubuntu').free/1e9, 1))
