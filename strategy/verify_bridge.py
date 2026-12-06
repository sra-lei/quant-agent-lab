#!/usr/bin/env python3
"""验证 zvt 能否读取桥接的数据"""
import warnings; warnings.filterwarnings('ignore')
from zvt.domain import Stock1dHfqKdata, Stock
import os, sqlite3

print("=== 验证桥接数据 ===\n")

# 1. 验证股票元数据
stocks = Stock.query_data(provider='em', limit=5)
if stocks is not None and len(stocks) > 0:
    print(f"✅ Stock元数据: {len(stocks)} 条（显示前5）")
    print(stocks[['entity_id','code','name','exchange']].to_string(index=False))
else:
    print("⬜ Stock元数据: 空")

# 2. 验证K线数据
print("\n--- 茅台日线 ---")
kdata = Stock1dHfqKdata.query_data(
    provider='em', entity_id='stock_sh_600519',
    order=Stock1dHfqKdata.timestamp.desc(), limit=5
)
if kdata is not None and len(kdata) > 0:
    print(f"✅ 读取成功: {len(kdata)} 条")
    print(kdata[['timestamp','close','volume']].to_string(index=False))
else:
    print("⬜ zvt query_data 返回空")
    # 直接SQLite检查
    db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
    conn = sqlite3.connect(db)
    cnt = conn.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata WHERE entity_id='stock_sh_600519'").fetchone()[0]
    first = conn.execute("SELECT timestamp FROM stock_1d_hfq_kdata WHERE entity_id='stock_sh_600519' ORDER BY timestamp LIMIT 1").fetchone()
    last = conn.execute("SELECT timestamp FROM stock_1d_hfq_kdata WHERE entity_id='stock_sh_600519' ORDER BY timestamp DESC LIMIT 1").fetchone()
    conn.close()
    print(f"  SQLite: {cnt} 条, {first[0]} ~ {last[0]}")

# 3. 试试不同provider
print("\n--- 尝试不同 provider ---")
for p in ['em', 'sina']:
    try:
        k = Stock1dHfqKdata.query_data(provider=p, entity_id='stock_sh_600519', limit=1)
        if k is not None and len(k) > 0:
            print(f"  provider={p}: ✅ 有数据")
        else:
            print(f"  provider={p}: 空")
    except Exception as e:
        print(f"  provider={p}: ❌ {e}")

print("\n✅ 验证完成")
