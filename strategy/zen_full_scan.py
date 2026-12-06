#!/usr/bin/env python3
"""全量缠论因子分析 - 活跃股底分型/中枢扫描"""
import warnings; warnings.filterwarnings('ignore')
import os, sqlite3
import pandas as pd

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')

conn = sqlite3.connect(DB)
last_date = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]

active = conn.execute(f"""
    SELECT entity_id FROM stock_1d_hfq_kdata
    WHERE timestamp >= date('{last_date}', '-10 days')
    GROUP BY entity_id ORDER BY SUM(turnover) DESC LIMIT 300
""").fetchall()
conn.close()

eids = [r[0] for r in active]

# 查名称
conn2 = sqlite3.connect(META)
names = {}
for eid in eids:
    r = conn2.execute("SELECT code, name FROM stock WHERE entity_id=?", (eid,)).fetchone()
    if r: names[eid] = f"{r[0]} {r[1]}"
conn2.close()

print(f"最近交易日: {last_date}")
print(f"扫描前 {len(eids)} 只活跃股...\n")

# 跑缠论因子
from zvt.factors.zen.zen_factor import ShakingFactor
sf = ShakingFactor(
    entity_ids=eids, start_timestamp='2026-01-01',
    end_timestamp=last_date, provider='em',
    only_compute_factor=False, only_load_factor=False,
)
sf.compute()

df = sf.factor_df
if df is None or len(df) == 0:
    print("❌ 空结果"); exit()

# === 1. 方向统计 ===
latest = df.groupby(level=0).last()
if 'current_direction' in latest.columns:
    print(f"📊 方向分布（{len(latest)}只最新状态）:")
    for d, c in latest['current_direction'].value_counts().items():
        print(f"   {d}: {c}")
    print()

# === 2. 底分型 ===
if 'fenxing_power' in df.columns:
    di = df[df['fenxing_power'].notna() & (df['fenxing_power'] > 0)]
    if len(di) > 0:
        recent_di = di[di.index.get_level_values('timestamp') >= pd.Timestamp(last_date) - pd.Timedelta(days=10)]
        latest_di = recent_di.groupby(level=0).last().sort_values('fenxing_power', ascending=False)
        
        print(f"🔽 底分型出现（近10日, {len(latest_di)}只, 按力度排序）:")
        print(f"   {'代码 名称':22s} | 力度 | 日期")
        print(f"   {'-'*22}-+-----+----------")
        for eid, row in latest_di.head(15).iterrows():
            name = names.get(eid, eid)[:22]
            ts = row.name[1] if isinstance(row.name, tuple) else ''
            print(f"   {name:22s} | {row['fenxing_power']:.4f} | {str(ts)[:10]}")
        print(f"   ...共{len(latest_di)}只\n")

# === 3. 笔（Bi）信号 ===
if 'bi_di' in df.columns:
    bi_di = df[df['bi_di'] == True]
    bi_ding = df[df['bi_ding'] == True]
    recent_bi = bi_di[bi_di.index.get_level_values('timestamp') >= pd.Timestamp('2026-06-01')]
    print(f"📏 笔信号（2026年6月以来）:")
    print(f"   笔底: {len(bi_di)}次")
    print(f"   笔顶: {len(bi_ding)}次")
    print(f"   6月后笔底: {len(recent_bi)}次\n")

# === 4. 中枢（二买候选）===
if 'zhongshu' in df.columns:
    zs = df[df['zhongshu'].notna()]
    if len(zs) > 0:
        print(f"🀄 有中枢结构的股票（{len(zs.groupby(level=0).size())}只, 二买候选）:")
        latest_zs = zs.groupby(level=0).last()
        for eid, row in latest_zs.head(10).iterrows():
            name = names.get(eid, eid)[:22]
            y0 = row.get('current_merge_zhongshu_y0', 0)
            y1 = row.get('current_merge_zhongshu_y1', 0)
            print(f"   {name:22s} | 中枢[{y0:.2f},{y1:.2f}]")
    else:
        print(f"🀄 中枢: 未形成（时间窗口不够）\n")

# === 5. 综合信号 ===
if 'bi_di' in df.columns and 'fenxing_power' in df.columns:
    # 近期同时有底分型+笔底 = 较强信号
    has_di_recent = set(recent_di.groupby(level=0).groups.keys()) if 'recent_di' in dir() else set()
    has_bi_recent = set(recent_bi.groupby(level=0).groups.keys()) if 'recent_bi' in dir() and len(recent_bi) > 0 else set()
    
    # 最新方向是up的
    up_stocks = set(latest[latest['current_direction'] == 'up'].index) if 'current_direction' in latest.columns else set()
    
    strong_signals = has_di_recent & has_bi_recent & up_stocks if up_stocks else has_di_recent & has_bi_recent
    if strong_signals:
        print(f"💪 多重信号共振（底分型+笔底+方向向上, {len(strong_signals)}只）:")
        for eid in sorted(strong_signals)[:10]:
            print(f"   {names.get(eid, eid)}")
    print()

print("✅ 分析完成")
