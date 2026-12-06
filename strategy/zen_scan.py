#!/usr/bin/env python3
"""缠论分析：找最近出现底分型 + 二买候选的股票"""
import warnings; warnings.filterwarnings('ignore')
import os, sqlite3
import pandas as pd

# 找最近成交量活跃的前200只
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META_DB = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
conn = sqlite3.connect(DB)
last_date = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]

active = conn.execute(f"""
    SELECT s.entity_id, s.code
    FROM stock_1d_hfq_kdata s
    WHERE s.timestamp >= date('{last_date}', '-10 days')
    GROUP BY s.entity_id
    ORDER BY SUM(s.turnover) DESC
    LIMIT 200
""").fetchall()

# 从meta查名称
conn2 = sqlite3.connect(META_DB)
name_map = {}
for eid, code in active:
    row = conn2.execute("SELECT name FROM stock WHERE entity_id=?", (eid,)).fetchone()
    name_map[eid] = f"{code} {row[0] if row else ''}"
conn2.close()
conn.close()

print(f"最近交易日: {last_date}")
print(f"分析成交量前200只活跃股票...\n")

# 跑缠论因子
from zvt.factors.zen.zen_factor import ShakingFactor
from zvt.domain import Stock

entity_ids = [r[0] for r in active]
name_map = {r[0]: r[1] for r in active}
# 补充名称
conn2 = sqlite3.connect(META_DB)
for eid in name_map:
    row = conn2.execute("SELECT name FROM stock WHERE entity_id=?", (eid,)).fetchone()
    if row:
        name_map[eid] = f"{name_map[eid]} {row[0]}"
conn2.close()

print("计算缠论分型/中枢...")
sf = ShakingFactor(
    entity_ids=entity_ids,
    start_timestamp='2026-04-01',
    end_timestamp=last_date,
    provider='em',
    only_compute_factor=False,
    only_load_factor=False,
)
sf.compute()

if sf.factor_df is not None and len(sf.factor_df) > 0:
    df = sf.factor_df.reset_index()
    
    # 去重列名
    df = df.loc[:, ~df.columns.duplicated()]
    
    print(f"  计算完成，总行数: {len(df)}")
    
    # 找最近5日有底分型的
    recent = df[df['timestamp'] >= pd.Timestamp(last_date) - pd.Timedelta(days=10)]
    
    # 检查底分型 (fenxing_power > 0 表示底分型力度)
    has_di = recent[recent['fenxing_power'].notna() & (recent['fenxing_power'] > 0)].copy()
    
    if len(has_di) > 0:
        print(f"\n🔽 出现底分型的股票:")
        latest_di = has_di[has_di['timestamp'] == has_di.groupby('entity_id')['timestamp'].transform('max')]
        for _, r in latest_di.iterrows():
            name = name_map.get(r['entity_id'], r['entity_id'])
            print(f"  {name:20s} | {str(r['timestamp'])[:10]} | 力度:{r['fenxing_power']:.4f}")
    else:
        print("\n🔽 无底分型信号")
    
    # 找有中枢的（盘整区域 → 二买候选）
    has_zhongshu = df[df['zhongshu'].notna()].copy()
    
    if len(has_zhongshu) > 0:
        print(f"\n🀄 有中枢结构（盘整/二买候选）的股票:")
        latest_zs = has_zhongshu[has_zhongshu['timestamp'] == has_zhongshu.groupby('entity_id')['timestamp'].transform('max')]
        for _, r in latest_zs.head(15).iterrows():
            name = name_map.get(r['entity_id'], r['entity_id'])
            zs_y0 = r.get('current_merge_zhongshu_y0', '?')
            zs_y1 = r.get('current_merge_zhongshu_y1', '?')
            print(f"  {name:20s} | 中枢区间:[{zs_y0:.2f}, {zs_y1:.2f}]")
    else:
        print("\n🀄 无中枢结构")
    
    # 统计状态
    print(f"\n📊 最新交易日状态:")
    latest_all = df[df['timestamp'] == df.groupby('entity_id')['timestamp'].transform('max')]
    print(f"  方向分布:")
    dirs = latest_all['current_direction'].value_counts()
    for d, cnt in dirs.items():
        print(f"    {d}: {cnt}只")
    
    bi_ding = latest_all['bi_ding'].sum()
    bi_di = latest_all['bi_di'].sum()
    print(f"  笔顶: {bi_ding} 笔底: {bi_di}")
    
else:
    print("❌ 因子计算返回空")

print("\n✅ 分析完成")
