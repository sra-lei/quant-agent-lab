#!/usr/bin/env python3
"""Add today's 日线二买 signals to TradingAgents-CN favorites"""
import requests, os, sqlite3
from datetime import datetime, timedelta

BASE = 'http://localhost'
s = requests.Session()
r = s.post(BASE + '/api/auth/login', json={'username': 'admin', 'password': '20260701'})
token = r.json().get('data', {}).get('access_token', '')
print(f'Login: {r.status_code}')
if not token:
    print('❌ 登录失败')
    exit(1)

s.headers.update({'Authorization': f'Bearer {token}'})

# Get existing favorites
r2 = s.get(BASE + '/api/favorites/')
existing = {f['stock_code'] for f in r2.json().get('data', [])}
print(f'现有自选: {len(existing)} 只')

# Get signals
tdb = os.path.expanduser('~/zvt-home/trade_signals.db')
conn = sqlite3.connect(tdb)
trade_date = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
rows = conn.execute('''
    SELECT stock_code, exchange, current_price, strength
    FROM daily_signals 
    WHERE trade_date = ?
    ORDER BY strength DESC
''', (trade_date,)).fetchall()
conn.close()
print(f'信号: {len(rows)} 只')

# Get names from meta DB
mdb = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
mconn = sqlite3.connect(mdb)
stocks = []
for code, exch, price, strength in rows:
    r2 = mconn.execute('SELECT name FROM stock WHERE code=?', (code,)).fetchone()
    name = r2[0] if r2 else '未知'
    stocks.append((code, name, strength, price))
mconn.close()

# Add to favorites
added = 0
for code, name, strength, price in stocks:
    if code in existing:
        print(f'  跳过 {code} {name} (已存在)')
        continue
    r3 = s.post(BASE + '/api/favorites/', json={
        'stock_code': code, 'stock_name': name, 'market': 'A股'
    })
    if r3.json().get('success'):
        added += 1
        print(f'  ✅ 添加 {code} {name} (力度:{strength:.4f})')
    else:
        print(f'  ❌ 失败 {code}: {r3.text[:100]}')

print(f'\n新增: {added} 只 | 现有: {len(existing)} 只 | 总: {len(existing)+added} 只')
print()
print('='*50)
print(f'📈 {trade_date} 日线二买候选 ({len(stocks)})')
print('='*50)
for code, name, strength, price in stocks:
    print(f'  {code} {name} | {price:.2f} | 力度:{strength:.4f}')
