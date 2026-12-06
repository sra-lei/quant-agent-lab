#!/usr/bin/env python3
"""缠论分析 v3 - 直接读MultiIndex"""
import warnings; warnings.filterwarnings('ignore')
import os, sqlite3
import pandas as pd

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
conn = sqlite3.connect(DB)
last_date = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
active = conn.execute(f"""
    SELECT entity_id FROM stock_1d_hfq_kdata
    WHERE timestamp >= date('{last_date}', '-10 days')
    GROUP BY entity_id ORDER BY SUM(turnover) DESC LIMIT 100
""").fetchall()
conn.close()

eids = [r[0] for r in active]
print(f"分析{len(eids)}只活跃股...\n")

from zvt.factors.zen.zen_factor import ShakingFactor
sf = ShakingFactor(
    entity_ids=eids, start_timestamp='2026-04-01',
    end_timestamp=last_date, provider='em',
    only_compute_factor=False, only_load_factor=False,
)
sf.compute()

df = sf.factor_df
if df is None or len(df) == 0:
    print("❌ 空结果"); exit()

# Direct MultiIndex access - level 0 = entity_id, level 1 = timestamp
cols = df.columns.tolist()
print(f"缠论因子列数: {len(cols)}")
print(f"关键列: bi_di={('bi_di' in cols)}, bi_ding={('bi_ding' in cols)}, "
      f"fenxing_power={('fenxing_power' in cols)}, zhongshu={('zhongshu' in cols)}")

# Get latest row for each stock
latest = df.groupby(level=0).last()

# 1. Direction distribution
if 'current_direction' in latest.columns:
    print(f"\n📊 方向分布:")
    for d, cnt in latest['current_direction'].value_counts().items():
        print(f"  {d}: {cnt}")

# 2. Stocks with 中枢 (consolidation zone = 二买候选)
if 'zhongshu' in latest.columns:
    has_zs = latest[latest['zhongshu'].notna()]
    print(f"\n🀄 有中枢的股票 ({len(has_zs)}只, 出二买候选):")
    for eid, row in has_zs.iterrows():
        y0 = row.get('current_merge_zhongshu_y0', '?')
        y1 = row.get('current_merge_zhongshu_y1', '?')
        print(f"  {eid:25s} | 中枢:[{y0:.2f},{y1:.2f}]" if y0 != '?' else f"  {eid:25s}")

# 3. Find bottom fractals (fenxing_power)
if 'fenxing_power' in df.columns:
    has_di = df[df['fenxing_power'].notna() & (df['fenxing_power'] > 0)]
    if len(has_di) > 0:
        # groupby entity, get last
        latest_di = has_di.groupby(level=0).last()
        print(f"\n🔽 近期有底分型的 ({len(latest_di)}只):")
        for eid, row in latest_di.iterrows():
            ts = row.name[1] if isinstance(row.name, tuple) else '?'
            print(f"  {eid:25s} | 力度:{row['fenxing_power']:.4f}")
    else:
        print(f"\n🔽 无底分型")

# 4. Bi (笔) strokes
if 'bi_di' in df.columns:
    bi_di_count = df[df['bi_di'] == True].groupby(level=0).size()
    bi_ding_count = df[df['bi_ding'] == True].groupby(level=0).size()
    if len(bi_di_count) > 0:
        print(f"\n📏 有笔底信号的: {len(bi_di_count)}只")
        print(f"   有笔顶信号的: {len(bi_ding_count)}只")
        # Show top by bi count
        top_bi = bi_di_count.sort_values(ascending=False).head(5)
        for eid, cnt in top_bi.items():
            print(f"    {eid}: {cnt}次")

print(f"\n✅ 分析完成")
