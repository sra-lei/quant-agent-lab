import os, re, sqlite3
LOG = "/home/ubuntu/.hermes/profiles/quant/cache/scratch/d1204/scan.log"
size = os.path.getsize(LOG)
win = min(size, 60 * 1024 * 1024)
with open(LOG, 'rb') as f:
    f.seek(size - win)
    tail = f.read().decode('utf-8', 'ignore')

lines = tail.splitlines()
markers = [l for l in lines if ('淘汰' in l or '通过' in l or '池A' in l and '扫描' not in l or '✅' in l or l.startswith('# 池') or l.startswith('## 池'))]
for l in markers[-40:]:
    print(l.strip()[:200])

print("\n=== signals db ===")
con = sqlite3.connect(os.path.expanduser("~/zvt-home/trade_signals.db"))
print([r[1] for r in con.execute("PRAGMA table_info(daily_signals)")])
rows = con.execute("SELECT stock_code, strength, current_price, main_tag FROM daily_signals WHERE signal_type='日线二买' AND trade_date='2026-12-04' ORDER BY strength DESC").fetchall()
print("count", len(rows))
for r in rows:
    print(r)
con.close()
