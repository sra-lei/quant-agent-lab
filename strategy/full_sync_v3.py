#!/usr/bin/env python3
"""
zvt 全量数据同步 v3（修复数据库锁死问题）
单线程写入，多线程拉数据
"""
import warnings
warnings.filterwarnings('ignore')
import os, sqlite3, time, queue, threading
from datetime import datetime
import akshare as ak
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed

ZVT_DATA_DIR = os.path.expanduser('~/zvt-home/data/em')

def should_include(code, name):
    code = str(code).strip(); name = str(name).strip()
    if 'ST' in name.upper():
        return False
    return code.startswith(('sh60', 'sz00', 'sz30'))

def parse_code(raw):
    raw = str(raw).strip()
    return raw[:2], raw[2:]

# ============================================================
# 第一步：同步股票列表
# ============================================================
def sync_stock_meta():
    print("[1/3] 同步股票列表并过滤...")
    stocks = ak.stock_zh_a_spot()
    mask = stocks.apply(lambda r: should_include(r['代码'], r['名称']), axis=1)
    filtered = stocks[mask].copy()
    print(f"  全市场: {len(stocks)} → 过滤后: {len(filtered)} 只")
    
    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_meta.db')
    conn = sqlite3.connect(db_path, timeout=30)
    
    count = 0
    for _, row in filtered.iterrows():
        raw = str(row['代码']).strip()
        exchange, code = parse_code(raw)
        eid = f"stock_{exchange}_{code}"
        try:
            conn.execute("""
                INSERT OR REPLACE INTO stock 
                (id, entity_id, code, name, exchange, entity_type, timestamp)
                VALUES (?, ?, ?, ?, ?, 'stock', ?)
            """, (eid, eid, code, row['名称'], exchange, datetime.now()))
            count += 1
        except:
            pass
    conn.commit(); conn.close()
    print(f"  ✅ 写入 {count} 只股票元数据")
    return filtered

# ============================================================
# 第二步：多线程拉数据 + 单线程写数据库
# ============================================================
def fetch_one(raw_code_eid):
    """只拉数据，不写DB，返回记录列表"""
    raw_code, eid = raw_code_eid
    exchange, code = parse_code(raw_code)
    end = datetime.now().strftime("%Y%m%d")
    try:
        df = ak.stock_zh_a_daily(symbol=raw_code, start_date="20200101", end_date=end, adjust="qfq")
    except:
        return (code, None)
    if df is None or len(df) == 0:
        return (code, None)
    
    records = []
    for _, row in df.iterrows():
        date = pd.Timestamp(row['date'])
        records.append((
            f"{eid}_{date.strftime('%Y%m%d')}",
            eid, code, '', '1d', 'em',
            float(row['open']), float(row['close']),
            float(row['high']), float(row['low']),
            float(row['volume']), float(row['amount']),
            0.0, 0.0, False, False,
            date.strftime('%Y-%m-%d %H:%M:%S')
        ))
    return (code, records)

def write_batch(records_list, code_list):
    """单线程批量写入数据库"""
    if not records_list:
        return 0
    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_1d_hfq_kdata.db')
    conn = sqlite3.connect(db_path, timeout=60)
    total = 0
    for records in records_list:
        try:
            conn.executemany("""
                INSERT OR REPLACE INTO stock_1d_hfq_kdata
                (id, entity_id, code, name, level, provider,
                 open, close, high, low, volume, turnover,
                 change_pct, turnover_rate,
                 is_limit_up, is_limit_down, timestamp)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, records)
            total += len(records)
        except Exception as e:
            pass
    conn.commit(); conn.close()
    return total

def batch_sync_kdata(stocks_df, max_workers=6, batch_size=50):
    """多线程拉，单线程批量写"""
    print(f"\n[2/3] 批量同步日线（{len(stocks_df)} 只，拉取并发{max_workers}，写入批次{batch_size}）...")
    
    tasks = []
    for _, row in stocks_df.iterrows():
        raw = str(row['代码']).strip()
        _, code = parse_code(raw)
        eid = f"stock_{parse_code(raw)[0]}_{code}"
        tasks.append((raw, eid))
    
    success = 0
    failed = []
    total_records = 0
    write_buffer = []  # 待写入缓存
    buffer_codes = []
    start_time = time.time()
    
    # 用迭代器逐个处理结果，每batch_size个写一次DB
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(fetch_one, t): t for t in tasks}
        
        for i, future in enumerate(as_completed(futures)):
            code, records = future.result()
            if records is not None:
                success += 1
                write_buffer.append(records)
                buffer_codes.append(code)
            else:
                failed.append(code)
            
            # 每 batch_size 个写一次
            if len(write_buffer) >= batch_size:
                n = write_batch(write_buffer, buffer_codes)
                total_records += n
                write_buffer, buffer_codes = [], []
            
            # 进度
            if (i + 1) % 100 == 0:
                elapsed = time.time() - start_time
                rate = (i + 1) / elapsed
                eta = (len(tasks) - i - 1) / rate if rate > 0 else 0
                print(f"  进度: {i+1}/{len(tasks)} | 成功: {success} | "
                      f"失败: {len(failed)} | 速率: {rate:.1f}只/秒 | "
                      f"数据:{total_records}条 | 剩余:{eta:.0f}s")
        
        # 写入最后一批
        if write_buffer:
            n = write_batch(write_buffer, buffer_codes)
            total_records += n
    
    elapsed = time.time() - start_time
    print(f"\n  ✅ 同步完成！")
    print(f"  成功: {success} 只 | 总K线条数: {total_records}")
    print(f"  失败: {len(failed)} 只 | 耗时: {elapsed:.0f}s ({elapsed/60:.1f}分钟)")

# ============================================================
# 第三步：验证
# ============================================================
def verify():
    print("\n[3/3] 验证数据...")
    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_1d_hfq_kdata.db')
    conn = sqlite3.connect(db_path, timeout=30)
    total = conn.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata").fetchone()[0]
    stocks_with_data = conn.execute("SELECT COUNT(DISTINCT entity_id) FROM stock_1d_hfq_kdata").fetchone()[0]
    last = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
    first = conn.execute("SELECT MIN(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
    conn.close()
    print(f"  总K线条数: {total}")
    print(f"  有数据的股票: {stocks_with_data} 只")
    print(f"  数据范围: {first} ~ {last}")
    
    from zvt.domain import Stock1dHfqKdata
    k = Stock1dHfqKdata.query_data(provider='em', entity_id='stock_sh_600519', limit=1)
    print(f"  zvt读取: {'✅ 可读' if k is not None and len(k) > 0 else '⬜ 异常'}")

if __name__ == '__main__':
    print("=" * 55)
    print("zvt 全量数据同步 v3（修复锁问题）")
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 55)
    
    stocks = sync_stock_meta()
    print(f"\n📦 开始同步 {len(stocks)} 只股票")
    batch_sync_kdata(stocks, max_workers=6, batch_size=100)
    verify()
    print("\n✅ 全量同步完成！")
