#!/usr/bin/env python3
"""查看zvt数据库的实际列名"""
import os, sqlite3

db_dir = os.path.expanduser('~/zvt-home/data/em')

for db_name in ['em_stock_meta.db', 'em_stock_1d_hfq_kdata.db']:
    db_path = os.path.join(db_dir, db_name)
    if os.path.exists(db_path):
        conn = sqlite3.connect(db_path)
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        for t in tables:
            print(f"\n=== {db_name} → {t[0]} ===")
            cols = conn.execute(f"PRAGMA table_info([{t[0]}])").fetchall()
            for c in cols:
                print(f"  {c[1]} ({c[2]})")
        conn.close()
