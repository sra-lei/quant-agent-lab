#!/usr/bin/env python3
import json, os
res = json.load(open(os.path.expanduser('~/zvt-home/sector_1118.json')))
res.sort(key=lambda x: -x['r5'])
print("rank  行业        5日     20日    单日    涨/跌   n")
for i, r in enumerate(res, 1):
    print("%2d  %-8s %+7.2f %+8.2f %+7.2f  %3d/%-3d %3d" % (i, r['ind'], r['r5'], r['r20'], r['r1'], r['up'], r['dn'], r['n']))
d = {r['ind']: (i, r) for i, r in enumerate(res, 1)}
for k in ['计算机', '建筑装饰', '医药生物', '食品饮料', '机械设备']:
    if k in d:
        i, r = d[k]
        print("POOL %-6s 5日排名 #%d (%+.2f%%) 20日 %+.2f%% 单日 %+.2f%%" % (k, i, r['r5'], r['r20'], r['r1']))
