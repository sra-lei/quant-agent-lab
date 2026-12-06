"""清理数据库：去重+只保留目标板块"""
import os, sqlite3

db_dir = os.path.expanduser('~/zvt-home/data/em')

# 清理 meta 表
conn = sqlite3.connect(os.path.join(db_dir, 'em_stock_meta.db'))
# 先看有多少
total = conn.execute("SELECT COUNT(*) FROM stock").fetchone()[0]
print(f"meta表当前: {total}")

# 删除非目标板块（纯数字代码旧格式或科创板/北交所）
conn.execute("""
    DELETE FROM stock WHERE code NOT LIKE 'sh60%' 
    AND code NOT LIKE 'sz00%' AND code NOT LIKE 'sz30%'
    AND code NOT LIKE '600%' AND code NOT LIKE '00%' 
    AND code NOT LIKE '001%' AND code NOT LIKE '002%'
    AND code NOT LIKE '300%' AND code NOT LIKE '301%'
""")
deleted_meta = total - conn.execute("SELECT COUNT(*) FROM stock").fetchone()[0]
print(f"删除了 {deleted_meta} 条非目标板块")

# 去重（保留最新的，entity_id为主键）
conn.execute("""
    DELETE FROM stock WHERE id NOT IN (
        SELECT MAX(id) FROM stock GROUP BY entity_id
    )
""")
dedup = total - deleted_meta - conn.execute("SELECT COUNT(*) FROM stock").fetchone()[0]
print(f"去重 {dedup} 条")

final_meta = conn.execute("SELECT COUNT(*) FROM stock").fetchone()[0]
conn.commit()
conn.close()
print(f"meta表最终: {final_meta}")

# 清理 kdata 表
conn2 = sqlite3.connect(os.path.join(db_dir, 'em_stock_1d_hfq_kdata.db'))
total_k = conn2.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata").fetchone()[0]
stocks_k = conn2.execute("SELECT COUNT(DISTINCT entity_id) FROM stock_1d_hfq_kdata").fetchone()[0]
print(f"\nkdata表: {total_k}条, {stocks_k}只股票")

# 检查是否有科创板数据混入
bad = conn2.execute("""
    SELECT COUNT(*) FROM stock_1d_hfq_kdata 
    WHERE entity_id LIKE 'stock_sh_688%' OR entity_id LIKE 'stock_sh_689%'
""").fetchone()[0]
if bad > 0:
    conn2.execute("""
        DELETE FROM stock_1d_hfq_kdata 
        WHERE entity_id LIKE 'stock_sh_688%' OR entity_id LIKE 'stock_sh_689%'
    """)
    conn2.commit()
    print(f"清理了 {bad} 条科创板数据")

final_k = conn2.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata").fetchone()[0]
final_s = conn2.execute("SELECT COUNT(DISTINCT entity_id) FROM stock_1d_hfq_kdata").fetchone()[0]
first = conn2.execute("SELECT MIN(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
last = conn2.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
conn2.close()
print(f"kdata表最终: {final_k}条, {final_s}只股票")
print(f"数据范围: {first} ~ {last}")
