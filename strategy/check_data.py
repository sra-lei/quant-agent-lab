#!/usr/bin/env python3
"""zvt - 用新浪数据源采集"""
import warnings
warnings.filterwarnings('ignore')

from zvt.domain import Stock, Stock1dHfqKdata

print("=" * 60)
print("zvt 新浪数据源采集测试")
print("=" * 60)

# 1. 先看现有数据库具体内容
import os, sqlite3
db_dir = os.path.expanduser('~/zvt-home/data/em')
for fname in ['em_stock_meta.db', 'em_block_meta.db']:
    db_path = os.path.join(db_dir, fname)
    if os.path.exists(db_path):
        conn = sqlite3.connect(db_path)
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        for t in tables:
            cnt = conn.execute(f"SELECT COUNT(*) FROM [{t[0]}]").fetchone()[0]
            print(f"  {fname}/{t[0]}: {cnt} 行")
        conn.close()

# 2. 尝试用新浪接口采集日线
print("\n--- 用新浪接口采集个股行情 ---")
try:
    # zvt 内部使用 SinaChinaBlockStockRecorder 等
    from zvt.recorders.sina import SinaChinaBlockStockRecorder
    from zvt.recorders.em import EMBlockRecorder
    
    # 先看看 block 数据
    from zvt.domain import Block
    blocks = Block.query_data(provider='em', limit=5)
    print(f"板块数据: {blocks}")
except Exception as e:
    print(f"  ❌ {e}")

# 3. 直接查 SQLite 看数据情况
print("\n--- 检查已有K线数据 ---")
for db_name in ['em_stock_1d_hfq_kdata.db', 'em_index_1d_kdata.db']:
    db_path = os.path.join(db_dir, db_name)
    if os.path.exists(db_path):
        conn = sqlite3.connect(db_path)
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        for t in tables:
            cnt = conn.execute(f"SELECT COUNT(*) FROM [{t[0]}]").fetchone()[0]
            if cnt > 0:
                # 看看有什么数据
                sample = conn.execute(f"SELECT * FROM [{t[0]}] LIMIT 2").fetchall()
                cols = [d[0] for d in conn.execute(f"PRAGMA table_info([{t[0]}])").fetchall()]
                print(f"  ✅ {db_name}/{t[0]}: {cnt} rows, cols={cols[:6]}")
                print(f"     样例: {sample[0] if sample else '空'}")
            else:
                print(f"  ⬜ {db_name}/{t[0]}: 空")
        conn.close()

print("\n✅ 检查完成")
