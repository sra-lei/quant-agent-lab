import os, sqlite3, akshare as ak
stocks = ak.stock_zh_a_spot()
filtered = []
for _, r in stocks.iterrows():
    raw = str(r['代码']).strip()
    name = str(r['名称']).strip()
    if 'ST' in name.upper(): continue
    if not raw.startswith(('sh60','sz00','sz30')): continue
    exchange = raw[:2]
    code = raw[2:]
    eid = f"stock_{exchange}_{code}"
    filtered.append((eid, eid, code, name, exchange, 'stock'))

print(f"过滤后: {len(filtered)} 只")
db = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
conn = sqlite3.connect(db)
conn.execute("DELETE FROM stock")
conn.executemany("""
    INSERT INTO stock 
    (id, entity_id, code, name, exchange, entity_type, timestamp)
    VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
""", filtered)
conn.commit()
total = conn.execute("SELECT COUNT(*) FROM stock").fetchone()[0]
conn.close()
print(f"meta写入: {total} 只")

db2 = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
conn2 = sqlite3.connect(db2)
cnt = conn2.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata").fetchone()[0]
stk = conn2.execute("SELECT COUNT(DISTINCT entity_id) FROM stock_1d_hfq_kdata").fetchone()[0]
first = conn2.execute("SELECT MIN(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
last = conn2.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
conn2.close()
print(f"kdata: {cnt}条, {stk}只, {first} ~ {last}")
