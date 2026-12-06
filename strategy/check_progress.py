import sqlite3, os
import sys
sys.stdout.reconfigure(line_buffering=True)

db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
print(f"检查: {db}")
if os.path.exists(db):
    conn = sqlite3.connect(db)
    conn.execute("PRAGMA busy_timeout=5000")
    cnt = conn.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata").fetchone()[0]
    stocks = conn.execute("SELECT COUNT(DISTINCT entity_id) FROM stock_1d_hfq_kdata").fetchone()[0]
    print(f"已有 {cnt} 条K线, {stocks} 只股票")
    conn.close()
else:
    print("数据库不存在")
