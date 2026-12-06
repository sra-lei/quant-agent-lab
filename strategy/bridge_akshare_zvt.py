#!/usr/bin/env python3
"""
zvt ↔ akshare 数据桥接 v2
用 akshare（新浪接口）获取数据，写入 zvt 的 SQLite 数据库
"""
import warnings
warnings.filterwarnings('ignore')

import os, sqlite3
from datetime import datetime
import akshare as ak
import pandas as pd

ZVT_DATA_DIR = os.path.expanduser('~/zvt-home/data/em')

def stock_code_to_entity_id(code):
    code = str(code).strip()
    if code.startswith('6') or code.startswith('9'):
        return f"stock_sh_{code}"
    elif code.startswith('0') or code.startswith('3') or code.startswith('2'):
        return f"stock_sz_{code}"
    elif code.startswith('4') or code.startswith('8'):
        return f"stock_bj_{code}"
    return f"stock_sh_{code}"

def sync_stock_meta():
    print("[1] 同步股票元数据...")
    stocks = ak.stock_zh_a_spot()
    
    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_meta.db')
    conn = sqlite3.connect(db_path)
    
    count = 0
    for _, row in stocks.iterrows():
        code = str(row['代码']).strip()
        if code.startswith('bj'):
            continue
        eid = stock_code_to_entity_id(code)
        exchange = eid.split('_')[1]
        name = row['名称']
        
        try:
            # stock 表有 entity_type, exchange, code, name, id, entity_id, timestamp
            conn.execute("""
                INSERT OR REPLACE INTO stock 
                (id, entity_id, code, name, exchange, entity_type, timestamp)
                VALUES (?, ?, ?, ?, ?, 'stock', ?)
            """, (eid, eid, code, name, exchange, datetime.now()))
            count += 1
        except Exception as e:
            print(f"    跳过 {code}: {e}")
    
    conn.commit()
    conn.close()
    print(f"  ✅ {count} 只股票写入")

def sync_kdata(entity_id, code, exchange, start="20200101"):
    symbol = f"{exchange}{code}"
    end = datetime.now().strftime("%Y%m%d")
    try:
        df = ak.stock_zh_a_daily(symbol=symbol, start_date=start, end_date=end, adjust="qfq")
    except Exception as e:
        return 0
    if df is None or len(df) == 0:
        return 0
    
    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_1d_hfq_kdata.db')
    conn = sqlite3.connect(db_path)
    
    records = []
    for _, row in df.iterrows():
        date = pd.Timestamp(row['date'])
        records.append((
        f"{entity_id}_{date.strftime('%Y%m%d')}",
        entity_id, code, '',
        '1d', 'em',
        float(row['open']), float(row['close']),
        float(row['high']), float(row['low']),
        float(row['volume']), float(row['amount']),
        0.0, 0.0,
        False, False,
        date.strftime('%Y-%m-%d %H:%M:%S')
        ))
    
    conn.executemany("""
        INSERT OR REPLACE INTO stock_1d_hfq_kdata
        (id, entity_id, code, name, level, provider,
         open, close, high, low, volume, turnover,
         change_pct, turnover_rate,
         is_limit_up, is_limit_down,
         timestamp)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, records)
    conn.commit()
    conn.close()
    return len(records)

if __name__ == '__main__':
    print("=" * 50)
    print("zvt ↔ akshare 数据桥接 v2")
    print("=" * 50)
    
    sync_stock_meta()
    
    print("\n[2] 测试：同步茅台(600519)...")
    n = sync_kdata('stock_sh_600519', '600519', 'sh')
    print(f"  ✅ 写入 {n} 条K线")
    
    # 验证
    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_1d_hfq_kdata.db')
    conn = sqlite3.connect(db_path)
    rows = conn.execute("""
        SELECT timestamp, open, close, volume 
        FROM stock_1d_hfq_kdata 
        WHERE entity_id='stock_sh_600519'
        ORDER BY timestamp DESC LIMIT 3
    """).fetchall()
    conn.close()
    for r in rows:
        print(f"    {r[0]} | O:{r[1]:.2f} C:{r[2]:.2f} V:{r[3]:.0f}")
    
    print(f"\n[3] 验证 zvt 能否读取...")
    from zvt.domain import Stock1dHfqKdata
    kdata = Stock1dHfqKdata.query_data(
        provider='em', entity_id='stock_sh_600519',
        order=Stock1dHfqKdata.timestamp.desc(), limit=3
    )
    if kdata is not None and len(kdata) > 0:
        print(f"  ✅ zvt 读取成功：{len(kdata)} 条")
        print(kdata[['timestamp','close']].to_string(index=False))
    else:
        print(f"  ⬜ zvt query_data 返回空，直接SQLite验证：")
    
    print("\n✅ 桥接完成！")
