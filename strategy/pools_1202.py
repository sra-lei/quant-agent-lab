import os, re, sqlite3, json
p = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/scan_1202.log')
size = os.path.getsize(p)
f = open(p, 'rb'); f.seek(max(0, size - 60*1024*1024)); data = f.read().decode('utf-8','ignore'); f.close()
print('log size MB', round(size/1e6,1))
lines = data.splitlines()
for key in ['池A','池B','池C','池D','池E']:
    hits = [l for l in lines if ('✅ '+key) in l or ('淘汰' in l and key in l)]
    for l in hits[-3:]:
        print(key, '|', l.strip()[:220])
print('\n--- 池E list from log ---')
pe = [l.strip() for l in lines if '## 池E' in l]
for l in pe[:30]:
    print(l[:200])

db = os.path.expanduser('~/zvt-home/trade_signals.db')
con = sqlite3.connect(db); cur = con.cursor()
print('\ncols:', [r[1] for r in cur.execute("PRAGMA table_info(daily_signals)")])
rows = cur.execute("""select stock_code, stock_name, strength, current_price, pct_3d, amplitude,
                      ma5, ma20, main_tag, signal_source from daily_signals
                      where trade_date='2026-12-02' order by strength desc""").fetchall()
print('\nrows 2026-12-02:', len(rows))
for r in rows:
    print(r)
con.close()
