#!/usr/bin/env python3
"""
zvt 增量数据同步脚本（优化版）
跳过 get_latest_dates 全表扫描，直接拉取缺失日期
"""
import warnings
warnings.filterwarnings('ignore')
import os, sqlite3, time
from datetime import datetime, timedelta
import akshare as ak
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed

ZVT_DATA_DIR = os.path.expanduser('~/zvt-home/data/em')

def should_include(code, name):
    code, name = str(code).strip(), str(name).strip()
    if 'ST' in name.upper() or '退' in name:
        return False
    return code.startswith(('sh60', 'sz00', 'sz30'))

def parse_code(raw):
    raw = str(raw).strip()
    return raw[:2], raw[2:]

def sync_stock_meta():
    """增量更新股票列表（仅当 meta 库为空或过期时）"""
    print("[1/3] 同步股票列表...")
    stocks = ak.stock_zh_a_spot()
    mask = stocks.apply(lambda r: should_include(r['代码'], r['名称']), axis=1)
    filtered = stocks[mask].copy()
    print(f"  全市场: {len(stocks)} → 过滤后: {len(filtered)} 只")
    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_meta.db')
    conn = sqlite3.connect(db_path, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    count = 0
    for _, row in filtered.iterrows():
        raw = str(row['代码']).strip()
        exchange, code = parse_code(raw)
        eid = f"stock_{exchange}_{code}"
        try:
            conn.execute("""INSERT OR REPLACE INTO stock 
                (id, entity_id, code, name, exchange, entity_type, timestamp)
                VALUES (?, ?, ?, ?, ?, 'stock', ?)""",
                (eid, eid, code, row['名称'], exchange, datetime.now()))
            count += 1
        except: pass
    conn.commit()
    conn.close()
    print(f"  ✅ {count} 只")
    return filtered

def _prev_close(db_name, table, eid, before):
    """该股票在 before 之前的最后一根收盘价，用于算增量首根的 change_pct。

    before 必须是本次写入的第一根日期 —— 否则幂等重写时会把当天自己当前收，
    change_pct 被算成 0。
    """
    try:
        conn = sqlite3.connect(os.path.join(ZVT_DATA_DIR, db_name), timeout=30)
        row = conn.execute(
            f"""SELECT close FROM {table}
                WHERE entity_id=? AND timestamp < ?
                ORDER BY timestamp DESC LIMIT 1""",
            (eid, before + " 00:00:00"),
        ).fetchone()
        conn.close()
        return float(row[0]) if row and row[0] else None
    except Exception:
        return None


def _build_records(df, eid, code, prev_close):
    records = []
    last = prev_close
    for _, row in df.iterrows():
        date = pd.Timestamp(row['date'])
        close = float(row['close'])
        # 没有前收就是 None（不拿 0 冒充）
        chg = round((close / last - 1) * 100, 4) if last else None
        records.append((
            f"{eid}_{date.strftime('%Y%m%d')}",
            eid, code, '', '1d', 'em',
            float(row['open']), close,
            float(row['high']), float(row['low']),
            float(row['volume']), float(row['amount']),
            chg, 0.0, False, False,
            date.strftime('%Y-%m-%d %H:%M:%S')
        ))
        last = close
    return records


def _persist(db_name, table, records):
    conn = sqlite3.connect(os.path.join(ZVT_DATA_DIR, db_name), timeout=60)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executemany(f"""INSERT OR REPLACE INTO {table}
        (id, entity_id, code, name, level, provider,
         open, close, high, low, volume, turnover,
         change_pct, turnover_rate, is_limit_up, is_limit_down, timestamp)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", records)
    conn.commit()
    conn.close()


def sync_one_stock(args):
    """同步一只股票：后复权写 hfq 库，不复权写 raw 库。

    两张表口径必须分开：
      * hfq 库给指标用（序列连续、不随除权漂移）
      * raw 库给报价用（真实成交价，止损/买入价必须用它）
    2026-12-03 之前这里写的是 adjust="qfq" 却存进 hfq 表，已修正。
    """
    raw_code, eid, start_date, end_date = args
    exchange, code = parse_code(raw_code)
    written = 0
    for adjust, db_name, table in (
        ("hfq", "em_stock_1d_hfq_kdata.db", "stock_1d_hfq_kdata"),
        ("", "em_stock_1d_kdata.db", "stock_1d_kdata"),
    ):
        try:
            df = ak.stock_zh_a_daily(symbol=raw_code, start_date=start_date,
                                     end_date=end_date, adjust=adjust)
        except Exception as e:
            return (code, written, f'fail[{adjust or "raw"}]:{str(e)[:30]}')
        if df is None or len(df) == 0:
            continue
        first_day = pd.Timestamp(df.iloc[0]['date']).strftime('%Y-%m-%d')
        prev = _prev_close(db_name, table, eid, first_day)
        _persist(db_name, table, _build_records(df, eid, code, prev))
        written += len(df)
    return (code, written, 'ok' if written else 'empty')


def main():
    print("=" * 55)
    print("zvt 增量数据同步（优化版）")
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 55)

    stocks = sync_stock_meta()

    # 直接用 MAX(timestamp) 快速定位最新完整日期
    print("[2/3] 检查最新日期...")
    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_1d_hfq_kdata.db')
    conn = sqlite3.connect(db_path, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    max_ts = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
    conn.close()
    print(f"  当前最新日期: {max_ts}")

    today_str = datetime.now().strftime("%Y%m%d")
    # 从最新日期次日开始拉取，最多拉昨天到今天
    if max_ts:
        last_dt = datetime.strptime(max_ts[:10], "%Y-%m-%d")
        start_date = (last_dt + timedelta(days=1)).strftime("%Y%m%d")
        # 也拉取昨天（如果昨天缺数据）
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y%m%d")
        if start_date > yesterday:
            start_date = yesterday  # 确保补上昨天
    else:
        start_date = "20250101"
    
    if start_date > today_str:
        print("\n✅ 所有数据已是最新！")
        return

    print(f"  拉取范围: {start_date} → {today_str}")
    
    # 构造任务列表：跳过不需要的股票
    tasks = []
    for _, row in stocks.iterrows():
        raw = str(row['代码']).strip()
        if not raw.startswith(('sh60', 'sz00', 'sz30')):
            continue
        exchange, code = parse_code(raw)
        eid = f"stock_{exchange}_{code}"
        tasks.append((raw, eid, start_date, today_str))
    
    print(f"\n📦 开始增量同步（{len(tasks)} 只，并发20）...")
    
    success, total_records = 0, 0
    start_time = time.time()
    
    with ThreadPoolExecutor(max_workers=20) as executor:
        futures = {executor.submit(sync_one_stock, t): t for t in tasks}
        for i, future in enumerate(as_completed(futures)):
            try:
                code, n, status = future.result()
            except Exception as e:
                print(f"线程异常: {e}")
                continue
            if status == 'ok':
                success += 1
                total_records += n
            elif status.startswith('empty'):
                success += 1  # 无新数据也算正常（节日/停牌）
            if (i + 1) % 200 == 0:
                elapsed = time.time() - start_time
                rate = (i + 1) / elapsed if elapsed > 0 else 0
                print(f"  进度: {i+1}/{len(tasks)} | 成功: {success} | "
                      f"速率: {rate:.1f}只/秒 | 耗时: {elapsed:.0f}s")
    
    elapsed = time.time() - start_time
    print(f"\n  ✅ 同步完成！")
    print(f"  成功: {success} 只 | 新增K线: {total_records} 条")
    print(f"  耗时: {elapsed:.0f}s")
    
    print("\n[3/3] 验证...")
    conn = sqlite3.connect(db_path, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    last = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
    today_cnt = conn.execute(f"SELECT COUNT(*) FROM stock_1d_hfq_kdata WHERE timestamp >= '{datetime.now().strftime('%Y-%m-%d')}'").fetchone()[0]
    print(f"  最新日期: {last}")
    print(f"  今日数据: {today_cnt} 条")
    conn.close()
    print("\n✅ 增量同步完成！")

if __name__ == '__main__':
    main()
