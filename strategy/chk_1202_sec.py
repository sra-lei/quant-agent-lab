import json, os
res = json.load(open(os.path.expanduser('~/zvt-home/sector_1202.json')))
r5s = sorted(res, key=lambda x: -x['r5']); r20s = sorted(res, key=lambda x: -x['r20'])
rank5 = {r['ind']: i + 1 for i, r in enumerate(r5s)}
rank20 = {r['ind']: i + 1 for i, r in enumerate(r20s)}
d = {r['ind']: r for r in res}
for k in ['通信', '电子', '计算机', '有色金属', '机械设备', '交通运输', '农林牧渔', '食品饮料', '环保', '煤炭', '银行', '公用事业', '房地产']:
    r = d.get(k)
    if not r: print(k, 'NA'); continue
    print("%-6s r1 %+6.2f%% r5 %+6.2f%% (中位%+6.2f%%) r20 %+6.2f%% (中位%+6.2f%%) 涨%d/跌%d n=%d | 5日#%d 20日#%d" % (
        k, r['r1'], r['r5'], r['r5m'], r['r20'], r['r20m'], r['up'], r['dn'], r['n'], rank5[k], rank20[k]))
print("\n5日 top5:", [(r['ind'], round(r['r5'], 2), round(r['r5m'], 2)) for r in r5s[:5]])
print("20日 top5:", [(r['ind'], round(r['r20'], 2)) for r in r20s[:5]])
