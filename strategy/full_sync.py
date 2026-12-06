#!/usr/bin/env python3
"""
zvt 全量数据同步脚本（修复版）
只同步：沪主板(sh60) + 深主板(sz00) + 创业板(sz30)，排除ST
数据源：akshare（新浪接口）→ zvt SQLite
"""
import warnings
warnings.filterwarnings('ignore')
import os, sqlite3, time
from datetime import datetime
import akshare as ak
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed

ZVT_DATA_DIR = os.path.expanduser('~/zvt-home/data/em')

# ============================================================
# 代码规则
# 新浪返回的代码格式：sh600000, sz000001, sz300001, bj920000
# ============================================================
def should_include(code, name):
    """过滤：只留主板+创业板，排除ST"""
    code = str(code).strip()
    name = str(name).strip()
    if 'ST' in name.upper():
        return False
    return code.startswith(('sh60', 'sz00', 'sz30'))

def parse_code(raw):
    """从sh600000中提取 exchange='sh', code='600000'"""
    raw = str(raw).strip()
    exchange = raw[:2]  # 'sh' or 'sz'
    code = raw[2:]      # 纯数字代码
    return exchange, code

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
    conn = sqlite3.connect(db_path)
    
    count = 0
    for _, row in filtered.iterrows():
        raw = str(row['代码']).strip()
        exchange, code = parse_code(raw)
        eid = f"stock_{exchange}_{code}"
        name = row['名称']
        
        try:
            conn.execute("""
                INSERT OR REPLACE INTO stock 
                (id, entity_id, code, name, exchange, entity_type, timestamp)
                VALUES (?, ?, ?, ?, ?, 'stock', ?)
            """, (eid, eid, code, name, exchange, datetime.now()))
            count += 1
        except:
            pass
    
    conn.commit()
    conn.close()
    print(f"  ✅ 写入 {count} 只股票元数据")
    return filtered

# ============================================================
# 第二步：批量同步日线
# ============================================================
def sync_one_stock(args):
    raw_code, eid = args
    exchange, code = parse_code(raw_code)
    # akshare新浪接口需要 sh600519 格式
    symbol = raw_code
    end = datetime.now().strftime("%Y%m%d")
    
    try:
        df = ak.stock_zh_a_daily(symbol=symbol, start_date="20200101", end_date=end, adjust="qfq")
    except Exception as e:
        return (code, 0, str(e))
    
    if df is None or len(df) == 0:
        return (code, 0, 'empty')
    
    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_1d_hfq_kdata.db')
    conn = sqlite3.connect(db_path)
    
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
    
    conn.executemany("""
        INSERT OR REPLACE INTO stock_1d_hfq_kdata
        (id, entity_id, code, name, level, provider,
         open, close, high, low, volume, turnover,
         change_pct, turnover_rate,
         is_limit_up, is_limit_down, timestamp)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, records)
    conn.commit()
    conn.close()
    
    return (code, len(records), 'ok')

def batch_sync_kdata(stocks_df, max_workers=3):
    print(f"\n[2/3] 批量同步日线（{len(stocks_df)} 只，并发{max_workers}）...")
    
    tasks = []
    for _, row in stocks_df.iterrows():
        raw = str(row['代码']).strip()
        exchange, code = parse_code(raw)
        eid = f"stock_{exchange}_{code}"
        tasks.append((raw, eid))
    
    success = 0
    total_records = 0
    failed = []
    start_time = time.time()
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(sync_one_stock, t): t for t in tasks}
        
        for i, future in enumerate(as_completed(futures)):
            code, n, status = future.result()
            if status == 'ok' and n > 0:
                success += 1
                total_records += n
            else:
                failed.append(code)
            
            if (i + 1) % 100 == 0:
                elapsed = time.time() - start_time
                rate = (i + 1) / elapsed
                eta = (len(tasks) - i - 1) / rate if rate > 0 else 0
                print(f"  进度: {i+1}/{len(tasks)} | 成功: {success} | 失败: {len(failed)} | "
                      f"速率: {rate:.1f}只/秒 | 剩余: {eta:.0f}s")
    
    elapsed = time.time() - start_time
    print(f"\n  ✅ 同步完成！")
    print(f"  成功: {success} 只 | 总K线条数: {total_records}")
    print(f"  失败: {len(failed)} 只")
    print(f"  耗时: {elapsed:.0f}s ({elapsed/60:.1f}分钟)")

# ============================================================
# 第三步：验证
# ============================================================
def verify():
    print("\n[3/3] 验证数据...")
    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_1d_hfq_kdata.db')
    conn = sqlite3.connect(db_path)
    
    total = conn.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata").fetchone()[0]
    stocks_with_data = conn.execute("""
        SELECT COUNT(DISTINCT entity_id) FROM stock_1d_hfq_kdata
    """).fetchone()[0]
    
    last = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
    first = conn.execute("SELECT MIN(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
    
    print(f"  总K线条数: {total}")
    print(f"  有数据的股票: {stocks_with_data} 只")
    print(f"  数据范围: {first} ~ {last}")
    conn.close()
    
    from zvt.domain import Stock1dHfqKdata
    k = Stock1dHfqKdata.query_data(provider='em', entity_id='stock_sh_600519', limit=1)
    print(f"  zvt读取: {'✅ 可读' if k is not None and len(k) > 0 else '⬜ 异常'}")
    return total

if __name__ == '__main__':
    print("=" * 55)
    print("zvt 全量数据同步（主板+创业板，排除ST）")
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 55)
    
    stocks = sync_stock_meta()
    
    print(f"\n📦 即将同步 {len(stocks)} 只股票（2020年至今）")
    print(f"⏱  预计耗时: ~{len(stocks) * 0.5 / 3:.0f}s ≈ {len(stocks) * 0.5 / 3 / 60:.1f}分钟")
    print("开始下载...\n")
    batch_sync_kdata(stocks, max_workers=3)
    verify()
    print("\n✅ 全量同步完成！")
