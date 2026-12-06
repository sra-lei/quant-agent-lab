#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""指数位置：上证 / 深证 / 创业板 vs MA20 / MA60（截至 2026-11-18 收盘）"""
import json, sys
import akshare as ak

TARGET = '2026-11-18'
SYMS = {'sh000001': '上证指数', 'sz399001': '深证成指', 'sz399006': '创业板指'}
res = {}

# 先试日线接口
for s, nm in SYMS.items():
    try:
        df = ak.stock_zh_index_daily(symbol=s)
        df['date'] = df['date'].astype(str).str[:10]
        df = df[df['date'] <= TARGET].tail(90).reset_index(drop=True)
        last = df.iloc[-1]
        c = float(last['close'])
        ma20 = float(df['close'].tail(20).mean())
        ma60 = float(df['close'].tail(60).mean())
        prev_c = float(df.iloc[-2]['close'])
        res[s] = {'name': nm, 'date': str(last['date']), 'close': c,
                  'chg': round((c / prev_c - 1) * 100, 2),
                  'ma20': round(ma20, 2), 'ma60': round(ma60, 2),
                  'vs20': round((c / ma20 - 1) * 100, 2), 'vs60': round((c / ma60 - 1) * 100, 2),
                  'src': 'daily'}
        print("%s %s 收 %.2f (%+.2f%%) MA20 %.2f (%+.2f%%) MA60 %.2f (%+.2f%%)" % (
            nm, last['date'], c, res[s]['chg'], ma20, res[s]['vs20'], ma60, res[s]['vs60']))
    except Exception as e:
        print("FAIL daily", s, type(e).__name__, e)

json.dump(res, open('/home/ubuntu/zvt-home/idx_1119.json', 'w'), ensure_ascii=False, indent=1)
