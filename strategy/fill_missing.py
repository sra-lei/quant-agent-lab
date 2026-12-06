"""找缺失的股票并补拉"""
import warnings; warnings.filterwarnings('ignore')
import os, sqlite3, time
import akshare as ak
import pandas as pd
from datetime import datetime

ZVT_DIR = os.path.expanduser('~/zvt-home/data/em')

# 找到缺失的股票
meta_db = os.path.join(ZVT_DIR, 'em_stock_meta.db')
kdata_db = os.path.join(ZVT_DIR, 'em_stock_1d_hfq_kdata.db')

conn_meta = sqlite3.connect(meta_db)
conn_kdata = sqlite3.connect(kdata_db)

all_stocks = conn_meta.execute("SELECT entity_id, code FROM stock").fetchall()
existing = set(r[0] for r in conn_kdata.execute(
    "SELECT DISTINCT entity_id FROM stock_1d_hfq_kdata").fetchall())

missing = [(eid, code) for eid, code in all_stocks if eid not in existing]
print(f"总股票: {len(all_stocks)}, 已有数据: {len(existing)}, 缺失: {len(missing)}")
if missing:
    print("缺失列表:")
    for eid, code in missing[:20]:
        print(f"  {eid} ({code})")

# 补拉缺失的
for eid, code in missing:
    exchange = eid.split('_')[1]
    symbol = f"{exchange}{code}"
    end = datetime.now().strftime("%Y%m%d")
    try:
        df = ak.stock_zh_a_daily(symbol=symbol, start_date="20200101", end_date=end, adjust="qfq")
    except:
        print(f"  ❌ {code}: 拉取失败")
        continue
    if df is None or len(df) == 0:
        continue
    
    records = []
    for _, row in df.iterrows():
        date = pd.Timestamp(row['date'])
        records.append((
            f"{eid}_{date.strftime('%Y%m%d')}", eid, code, '',
            '1d', 'em',
            float(row['open']), float(row['close']),
            float(row['high']), float(row['low']),
            float(row['volume']), float(row['amount']),
            0.0, 0.0, False, False,
            date.strftime('%Y-%m-%d %H:%M:%S')
        ))
    
    conn_kdata.executemany("""
        INSERT OR REPLACE INTO stock_1d_hfq_kdata
        (id, entity_id, code, name, level, provider,
         open, close, high, low, volume, turnover,
         change_pct, turnover_rate,
         is_limit_up, is_limit_down, timestamp)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, records)
    conn_kdata.commit()
    print(f"  ✅ {code}: {len(records)}条")

conn_meta.close()
conn_kdata.close()

# 最终统计
conn_final = sqlite3.connect(kdata_db)
final_cnt = conn_final.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata").fetchone()[0]
final_stocks = conn_final.execute("SELECT COUNT(DISTINCT entity_id) FROM stock_1d_hfq_kdata").fetchone()[0]
conn_final.close()
print(f"\n最终数据: {final_cnt}条, {final_stocks}只股票")
