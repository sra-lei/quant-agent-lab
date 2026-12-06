#!/usr/bin/env python3
"""查看zvt数据库schema，然后通过akshare（新浪）采集数据写入zvt"""
import warnings
warnings.filterwarnings('ignore')

import os, sqlite3
from datetime import datetime

db_dir = os.path.expanduser('~/zvt-home/data/em')

# 1. 看 K线数据库的 schema
print("=== K线数据库 Schema ===")
db_path = os.path.join(db_dir, 'em_stock_1d_hfq_kdata.db')
if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    for t in tables:
        print(f"\n表: {t[0]}")
        cols = conn.execute(f"PRAGMA table_info([{t[0]}])").fetchall()
        for c in cols:
            print(f"  {c[1]} ({c[2]})")
    conn.close()

# 2. 用 akshare 通过新浪接口获取数据
import akshare as ak
import pandas as pd

print("\n\n=== 通过新浪接口获取数据 ===")

# 股票列表（新浪）
print("\n[1] 获取股票列表...")
try:
    stocks = ak.stock_zh_a_spot()
    print(f"  获取到 {len(stocks)} 只股票")
    print(stocks.head(3))
except Exception as e:
    print(f"  ❌ {e}")

# 日线数据（新浪）
print("\n[2] 获取贵州茅台日线...")
try:
    hist = ak.stock_zh_a_daily(symbol="sh600519", start_date="20250101", end_date="20260709", adjust="qfq")
    print(f"  获取到 {len(hist)} 条记录")
    print(hist.tail(3))
except Exception as e:
    print(f"  ❌ {e}")

print("\n✅ 完成")
