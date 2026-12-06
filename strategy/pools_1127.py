import os, re, sqlite3
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1127.log'
print('log GB:', round(os.path.getsize(p)/1e9,2))
keep = []
with open(p, 'rb') as f:
    for raw in f:
        if b'\xe2\x9c\x85' in raw or '池' in raw.decode('utf-8','ignore'):
            line = raw.decode('utf-8','ignore').strip()
            if line and ('池A' in line or '池B' in line or '池C' in line or '池D' in line or '池E' in line or '完成' in line):
                keep.append(line[:200])
seen = []
for l in keep:
    if l not in seen:
        seen.append(l)
for l in seen[-30:]:
    print('|', l)
print('=== DB check')
con = sqlite3.connect(os.path.expanduser('~/zvt-home/trade_signals.db'))
cur = con.cursor()
cur.execute("SELECT trade_date, signal_type, signal_source, count(*) FROM daily_signals GROUP BY trade_date, signal_type, signal_source ORDER BY trade_date DESC LIMIT 6")
for r in cur.fetchall(): print(r)
cur.execute("SELECT stock_code, stock_name, strength FROM daily_signals WHERE trade_date='2026-11-27' ORDER BY strength DESC")
print('today rows:', cur.fetchall())
con.close()
