#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""指数位置：上证/深成/创业板 收盘 vs MA20/MA60（2026-11-20 盘前，基于 11-19 收盘）"""
import akshare as ak
import pandas as pd, json, os

# 11-19 收盘价（15:10 新浪快照实测值，见 2026-11-19-signals.md）
FALLBACK = {'sh000001': (3577.62, -0.28), 'sz399001': (10583.20, -0.71), 'sz399006': (2293.34, -0.79)}
NAME = {'sh000001': '上证指数', 'sz399001': '深证成指', 'sz399006': '创业板指'}
out = {}
for sym, nm in NAME.items():
    try:
        df = ak.stock_zh_index_daily(symbol=sym)
        df['date'] = df['date'].astype(str)
        df = df.tail(120).reset_index(drop=True)
        last_date = df['date'].iloc[-1]
        closes = list(df['close'].astype(float))
        # 若日线还没到 11-19，用实测收盘补
        if last_date < '2026-11-19':
            closes.append(FALLBACK[sym][0])
            last_date = '2026-11-19(spot补)'
        ma20 = sum(closes[-20:]) / 20
        ma60 = sum(closes[-60:]) / 60
        c = closes[-1]
        prevc = closes[-2]
        rec = {'name': nm, 'close': round(c, 2), 'chg': round((c / prevc - 1) * 100, 2),
               'ma20': round(ma20, 2), 'ma60': round(ma60, 2),
               'd20': round((c / ma20 - 1) * 100, 2), 'd60': round((c / ma60 - 1) * 100, 2),
               'last_date': last_date,
               'low20': round(min(long for long in
                                  (df['low'].astype(float).tail(20).tolist() + ([c] if 'spot' in str(last_date) else []))), 2),
               'high20': round(max(df['high'].astype(float).tail(20).tolist()), 2)}
        out[sym] = rec
        print("%s %s 收%.2f (%+.2f%%) MA20 %.2f (%.2f%%) MA60 %.2f (%.2f%%) 20日高 %.2f 低 %.2f [数据至 %s]" % (
            sym, nm, rec['close'], rec['chg'], rec['ma20'], rec['d20'], rec['ma60'], rec['d60'],
            rec['high20'], rec['low20'], last_date))
    except Exception as e:
        print(sym, nm, "FAIL", repr(e)[:200])
json.dump(out, open(os.path.expanduser('~/zvt-home/idx_1120.json'), 'w'), ensure_ascii=False)
