#!/usr/bin/env python3
"""缠论因子测试 - 少量股票验证"""
import warnings; warnings.filterwarnings('ignore')
import os, sqlite3
import pandas as pd
from datetime import datetime

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
conn = sqlite3.connect(DB)
last_date = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
conn.close()

# 选5只成交量最大的做测试
from zvt.factors.zen.zen_factor import TrendingFactor, ShakingFactor
from zvt.domain import Stock

test_ids = [
    'stock_sh_600519',  # 茅台
    'stock_sz_000001',  # 平安银行
    'stock_sz_000858',  # 五粮液
    'stock_sh_600036',  # 招商银行
    'stock_sz_300750',  # 宁德时代
]

print(f"测试股票: {len(test_ids)} 只")
print(f"时间范围: 2026-01-01 ~ {last_date}\n")

# 跑 TrendingFactor
print("[1/2] 计算趋势状态（TrendingFactor）...")
tf = TrendingFactor(
    entity_ids=test_ids,
    start_timestamp='2026-01-01',
    end_timestamp=last_date,
    provider='em',
    only_compute_factor=False,
    only_load_factor=False,
)
tf.compute()

if tf.result_df is not None and len(tf.result_df) > 0:
    result = tf.result_df.reset_index()
    
    # 最近一天状态
    latest = result[result['timestamp'] == result.groupby('entity_id')['timestamp'].transform('max')].copy()
    
    print(f"\n结果: {len(result)} 条信号")
    print(f"\n📊 各股票最新状态:")
    for _, r in latest.iterrows():
        state = "✅ 好状态" if r['filter_result'] else "⬜ 普通"
        print(f"  {r['entity_id']}: {state} (日期:{r['timestamp']})")
    
    # 看看所有状态变化
    print(f"\n📈 状态变化（好状态为True时表示上升趋势）：")
    for eid in test_ids:
        stock = result[result['entity_id'] == eid].tail(10)
        states = stock[['timestamp', 'filter_result']].values
        good = sum(1 for _, v in states if v)
        print(f"  {eid}: 近10日中 {good} 天好状态")
else:
    print("  ❌ 无结果")

# 跑 ShakingFactor（震荡识别）
print(f"\n[2/2] 计算盘整状态（ShakingFactor）...")
sf = ShakingFactor(
    entity_ids=test_ids,
    start_timestamp='2026-01-01',
    end_timestamp=last_date,
    provider='em',
    only_compute_factor=False,
    only_load_factor=False,
)
sf.compute()

if sf.factor_df is not None and len(sf.factor_df) > 0:
    df = sf.factor_df.reset_index()
    latest2 = df[df['timestamp'] == df.groupby('entity_id')['timestamp'].transform('max')]
    
    print(f"\n📊 中枢/盘整状态:")
    for _, r in latest2.iterrows():
        zs = r.get('current_merge_zhongshu_y0', None)
        print(f"  {r['entity_id']}: 中枢区间={'有' if pd.notna(zs) else '无'}")
else:
    print("  ❌ 无结果")

print("\n✅ 测试完成")
