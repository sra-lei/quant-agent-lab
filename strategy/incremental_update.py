#!/usr/bin/env python3
"""增量更新日线数据 - 只拉最新数据"""
import warnings; warnings.filterwarnings('ignore')
import os, sqlite3, time
from datetime import datetime, timedelta
import akshare as ak
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')

# 查到的最新日期
conn = sqlite3.connect(DB)
last_date = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
conn.close()
print(f"数据库中已有: ~{last_date}")

# 从meta读取所有股票
conn2 = sqlite3.connect(META)
stocks = conn2.execute("SELECT entity_id, code FROM stock").fetchall()
conn2.close()
print(f"股票数: {len(stocks)}")

# 需要拉取的起始日期
start_str = last_date[:10]
today_str = datetime.now().strftime('%Y-%m-%d')
print(f"增量区间: {start_str} ~ {today_str}")

if today_str <= start_str:
    print("数据已是最新，无需更新")
    exit()

# 批量拉取
def fetch_one(args):
    eid, code = args
    exchange = eid.split('_')[1]
    symbol = f"{exchange}{code}"
    try:
        df = ak.stock_zh_a_daily(symbol=symbol, start_date=start_str, end_date=today_str, adjust="qfq")
    except:
        return (code, None)
    if df is None or len(df) == 0:
        return (code, None)
    
    records = []
    for _, row in df.iterrows():
        date = pd.Timestamp(row['date'])
        # 跳过已有的
        if str(date)[:10] <= start_str:
            continue
        records.append((
            f"{eid}_{date.strftime('%Y%m%d')}", eid, code, '',
            '1d', 'em',
            float(row['open']), float(row['close']),
            float(row['high']), float(row['low']),
            float(row['volume']), float(row['amount']),
            0.0, 0.0, False, False,
            date.strftime('%Y-%m-%d %H:%M:%S')
        ))
    return (code, records)

print(f"\n增量更新 {len(stocks)} 只股票...")
start_time = time.time()
success = 0
total_records = 0
write_buffer = []

with ThreadPoolExecutor(max_workers=6) as executor:
    futures = {executor.submit(fetch_one, s): s for s in stocks}
    
    for i, future in enumerate(as_completed(futures)):
        code, records = future.result()
        if records and len(records) > 0:
            success += 1
            write_buffer.extend(records)
            total_records += len(records)
        
        # 每200条写一次DB
        if len(write_buffer) >= 200:
            db = sqlite3.connect(DB)
            try:
                db.executemany("""
                    INSERT OR REPLACE INTO stock_1d_hfq_kdata
                    (id, entity_id, code, name, level, provider,
                     open, close, high, low, volume, turnover,
                     change_pct, turnover_rate,
                     is_limit_up, is_limit_down, timestamp)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, write_buffer)
                db.commit()
            except Exception as e:
                print(f"  DB写入错: {e}")
            db.close()
            write_buffer = []
        
        if (i+1) % 200 == 0:
            elapsed = time.time() - start_time
            print(f"  进度: {i+1}/{len(stocks)} | 有更新: {success} | 新增条数: {total_records} | {elapsed:.0f}s")

# 最后一批
if write_buffer:
    db = sqlite3.connect(DB)
    try:
        db.executemany("""
            INSERT OR REPLACE INTO stock_1d_hfq_kdata
            (id, entity_id, code, name, level, provider,
             open, close, high, low, volume, turnover,
             change_pct, turnover_rate,
             is_limit_up, is_limit_down, timestamp)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, write_buffer)
        db.commit()
    except Exception as e:
        print(f"  DB写入错: {e}")
    db.close()

elapsed = time.time() - start_time
print(f"\n✅ 更新完成！")
print(f"  有新增数据的股票: {success}")
print(f"  新增K线条数: {total_records}")
print(f"  耗时: {elapsed:.0f}s")
