import os, sqlite3
conn = sqlite3.connect(os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db'))

dup = conn.execute("SELECT entity_id, COUNT(*) as cnt FROM stock GROUP BY entity_id HAVING cnt > 1").fetchall()
print(f"有 {len(dup)} 只股票有重复记录")
if dup:
    print(f"例如: {dup[0]}")

# 删掉code带sh/sz前缀的（旧格式）
conn.execute("DELETE FROM stock WHERE code LIKE 'sh%' OR code LIKE 'sz%'")
deleted = conn.execute("SELECT changes()").fetchone()[0]
print(f"删除了 {deleted} 条")

total = conn.execute("SELECT COUNT(*) FROM stock").fetchone()[0]
stocks = conn.execute("SELECT COUNT(DISTINCT entity_id) FROM stock").fetchone()[0]
print(f"meta最终: {total}条, {stocks}只")
conn.commit(); conn.close()
