#!/usr/bin/env python3
"""缠论分析 v2 - 直接查原始信号"""
import warnings; warnings.filterwarnings('ignore')
import os, sqlite3
import pandas as pd

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
conn = sqlite3.connect(DB)
last_date = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
print(f"最近交易日: {last_date}")

# 成交量前200
active = conn.execute(f"""
    SELECT entity_id, code FROM stock_1d_hfq_kdata
    WHERE timestamp >= date('{last_date}', '-10 days')
    GROUP BY entity_id ORDER BY SUM(turnover) DESC LIMIT 200
""").fetchall()
conn.close()

eids = [r[0] for r in active]
print(f"分析前{len(eids)}只活跃股...")

# 跑 ShakingFactor
from zvt.factors.zen.zen_factor import ShakingFactor
sf = ShakingFactor(
    entity_ids=eids, start_timestamp='2026-04-01',
    end_timestamp=last_date, provider='em',
    only_compute_factor=False, only_load_factor=False,
)
sf.compute()

if sf.factor_df is None or len(sf.factor_df) == 0:
    print("❌ 空结果")
    exit()

df = sf.factor_df.copy()

# ---- 查底分型 ----
# fenxing_power > 0 表示底分型
if 'fenxing_power' in df.columns:
    di = df[df['fenxing_power'].notna() & (df['fenxing_power'] > 0)].copy()
    if len(di) > 0:
        di = di.reset_index()
        # 最近N天
        di_recent = di[di['timestamp'] >= pd.Timestamp(last_date) - pd.Timedelta(days=15)]
        print(f"\n🔽 近期出现底分型的股票 ({len(di_recent)}条):")
        latest_di = di_recent.loc[di_recent.groupby('entity_id')['timestamp'].idxmax()]
        for _, r in latest_di.iterrows():
            print(f"  {r['entity_id']:25s} | {str(r['timestamp'])[:10]} | 力度:{r['fenxing_power']:.4f}")
    else:
        print("\n🔽 无底分型")

# ---- 查笔（顶/底分型连线） ----
if 'bi_di' in df.columns:
    bi = df[df['bi_di'] == True].copy()
    if len(bi) > 0:
        bi = bi.reset_index()
        bi_recent = bi[bi['timestamp'] >= pd.Timestamp(last_date) - pd.Timedelta(days=20)]
        print(f"\n📏 近期出现笔底信号 ({len(bi_recent)}条):")
        for _, r in bi_recent.iterrows():
            print(f"  {r['entity_id']:25s} | {str(r['timestamp'])[:10]}")

# ---- 中枢 ----
if 'zhongshu' in df.columns:
    zs = df[df['zhongshu'].notna()].copy()
    if len(zs) > 0:
        zs = zs.reset_index()
        zs_recent = zs[zs['timestamp'] >= pd.Timestamp(last_date) - pd.Timedelta(days=20)]
        print(f"\n🀄 有中枢的股票 ({len(zs_recent)}条, 可能出二买):")
        # 去重显示
        unique_zs = zs_recent.drop_duplicates(subset='entity_id')
        for _, r in unique_zs.iterrows():
            print(f"  {r['entity_id']:25s} | {str(r['timestamp'])[:10]}")

# ---- 方向统计 ----
if 'current_direction' in df.columns:
    latest = df.groupby(level=0).last()
    dirs = latest['current_direction'].value_counts()
    print(f"\n📊 方向分布:")
    for d, cnt in dirs.items():
        print(f"  {d}: {cnt}")

print("\n✅ 分析完成")
