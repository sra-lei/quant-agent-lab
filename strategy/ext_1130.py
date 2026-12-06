import os, re, sqlite3
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1130.log'
pool = {}
sig = []
with open(p, 'rb') as f:
    for raw in f:
        try:
            ln = raw.decode('utf-8', 'ignore')
        except Exception:
            continue
        if '✅ 池' in ln or '✅ 完成' in ln:
            pool[ln.strip()[:220]] = pool.get(ln.strip()[:220], 0) + 1
        if ln.startswith('## 池E') or '## 池E' in ln:
            sig.append(ln.strip()[:200])
print('=== pool summary lines ===')
for k, v in pool.items():
    print(v, '|', k)
print('\n=== 池E entries in log ===')
for s in sig[-12:]:
    print(s)

db = os.path.expanduser('~/zvt-home/trade_signals.db')
con = sqlite3.connect(db)
cols = [c[1] for c in con.execute("PRAGMA table_info(daily_signals)")]
print('\ncols:', cols)
rows = con.execute("SELECT * FROM daily_signals WHERE trade_date='2026-11-30'").fetchall()
print('rows today:', len(rows))
for r in rows:
    print(dict(zip(cols, r)))
print('\nrecent dates:', con.execute("SELECT trade_date, count(*) FROM daily_signals GROUP BY trade_date ORDER BY trade_date DESC LIMIT 6").fetchall())
con.close()
