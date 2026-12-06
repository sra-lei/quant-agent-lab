#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查日线库最新交易日（2026-11-26 盘前）"""
import os, sqlite3
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
cur = con.cursor()
mx = cur.execute("SELECT MAX(timestamp), COUNT(*) FROM stock_1d_hfq_kdata").fetchone()
print("MAX timestamp =", mx[0], "| total rows =", mx[1])
dates = [r[0][:10] for r in cur.execute(
    "SELECT DISTINCT timestamp FROM stock_1d_hfq_kdata WHERE timestamp>='2026-11-10' ORDER BY timestamp")]
print("近期交易日:", dates)
last = dates[-1]
cnt = cur.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata WHERE timestamp=?", (last + ' 00:00:00',)).fetchone()[0]
print(f"最新日 {last} 行数 = {cnt}")
con.close()
