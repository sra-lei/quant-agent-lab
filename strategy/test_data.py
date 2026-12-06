#!/usr/bin/env python3
"""zvt 数据采集 - 用zvt内置的query方式"""
import warnings
warnings.filterwarnings('ignore')

from zvt.domain import Stock, Stock1dHfqKdata
from zvt.contract.api import get_db_session
from zvt.utils.time_utils import to_pd_timestamp
import pandas as pd

print("=" * 60)
print("zvt 数据采集测试")
print("=" * 60)

# 1. 查看已有数据 - 用 query_data 方式
print("\n[1/3] 查看股票列表...")
try:
    stocks = Stock.query_data(provider='em', limit=5)
    print(f"  已缓存股票: {len(stocks) if stocks is not None else 0}")
    if stocks is not None and len(stocks) > 0:
        print(stocks[['entity_id','code','name','list_date']].to_string(index=False))
    else:
        print("  数据库为空，开始采集...")
        from zvt.recorders.em import EMStockRecorder
        recorder = EMStockRecorder()
        recorder.run()
        stocks = Stock.query_data(provider='em', limit=5)
        print(f"  采集完成！共 {len(stocks) if stocks is not None else 0} 只")
except Exception as e:
    print(f"  {e}")

# 2. 采集日线
print("\n[2/3] 采集日线行情...")
targets = ['stock_sh_600519', 'stock_sz_000001']
for tid in targets:
    try:
        # 先看有没有数据
        kdata = Stock1dHfqKdata.query_data(
            provider='em', entity_id=tid,
            order=Stock1dHfqKdata.timestamp.desc(), limit=3
        )
        if kdata is not None and len(kdata) > 0:
            print(f"  ✅ {tid}: 已有数据")
            print(kdata[['entity_id','timestamp','close','volume']].to_string(index=False))
        else:
            print(f"  ⏳ {tid}: 开始采集...")
            from zvt.recorders.em import EMStockKdataRecorder
            r = EMStockKdataRecorder(entity_ids=[tid], force_update=True)
            r.run()
            kdata = Stock1dHfqKdata.query_data(
                provider='em', entity_id=tid,
                order=Stock1dHfqKdata.timestamp.desc(), limit=3
            )
            print(f"  ✅ 完成！")
            print(kdata[['entity_id','timestamp','close','volume']].to_string(index=False))
    except Exception as e:
        print(f"  ❌ {tid}: {e}")

# 3. 数据概览
print("\n[3/3] 看看数据库有哪些表...")
import os, sqlite3
db_dir = os.path.expanduser('~/zvt-home/data/em')
if os.path.exists(db_dir):
    dbs = [f for f in os.listdir(db_dir) if f.endswith('.db')]
    print(f"  📁 数据库文件: {dbs}")
    if dbs:
        # 查看最近一个db的表
        conn = sqlite3.connect(os.path.join(db_dir, dbs[0]))
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        print(f"  📊 表: {[t[0] for t in tables[:15]]}")
        conn.close()

print("\n✅ 完成！")
