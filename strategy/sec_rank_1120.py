#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, os, akshare as ak

res = json.load(open(os.path.expanduser('~/zvt-home/sector_1120.json')))
r5 = sorted(res, key=lambda x: -x['r5'])
r20 = sorted(res, key=lambda x: -x['r20'])
r1 = sorted(res, key=lambda x: -x['r1'])
rank5 = {r['ind']: i + 1 for i, r in enumerate(r5)}
rank20 = {r['ind']: i + 1 for i, r in enumerate(r20)}
rank1 = {r['ind']: i + 1 for i, r in enumerate(r1)}
d = {r['ind']: r for r in res}
print("== 全行业 5日排序（共 %d 个）==" % len(res))
for r in r5:
    print("%2d %-6s 5日%+7.2f%% 20日%+7.2f%%(#%2d) 单日%+6.2f%%(#%2d) 涨%d/跌%d" % (
        rank5[r['ind']], r['ind'], r['r5'], r['r20'], rank20[r['ind']], r['r1'], rank1[r['ind']], r['up'], r['dn']))
print("\n== 关注行业（信号池）==")
for k in ['社会服务', '电力设备', '建筑装饰', '建筑材料', '煤炭', '机械设备', '电子', '医药生物', '传媒', '食品饮料', '计算机']:
    r = d.get(k)
    if r:
        print("%-6s 5日%+7.2f%%(#%2d) 20日%+7.2f%%(#%2d) 单日%+6.2f%%(#%2d) 涨%d/跌%d" % (
            k, r['r5'], rank5[k], r['r20'], rank20[k], r['r1'], rank1[k], r['up'], r['dn']))

print("\n== 指数近6日 ==")
for sym in ['sh000001', 'sz399001', 'sz399006']:
    df = ak.stock_zh_index_daily(symbol=sym)
    df['date'] = df['date'].astype(str)
    t = df.tail(6)
    print(sym)
    for _, x in t.iterrows():
        print("   %s O%.2f H%.2f L%.2f C%.2f V%.0f" % (x['date'], x['open'], x['high'], x['low'], x['close'], x.get('volume', 0)))
