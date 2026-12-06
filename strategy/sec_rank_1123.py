import json
res = json.load(open('/home/ubuntu/zvt-home/sector_1123.json'))
r5 = sorted(res, key=lambda x: -x['r5']); r20 = sorted(res, key=lambda x: -x['r20'])
k5 = {r['ind']: i + 1 for i, r in enumerate(r5)}; k20 = {r['ind']: i + 1 for i, r in enumerate(r20)}
d = {r['ind']: r for r in res}
print('n=', len(res))
for k in ['有色金属', '交通运输', '电力设备', '社会服务', '建筑装饰', '银行']:
    r = d.get(k)
    if r: print("%-5s 5日%+6.2f%%(#%2d/%d) 20日%+6.2f%%(#%2d) 单日%+6.2f%% 涨%d/跌%d n=%d" % (k, r['r5'], k5[k], len(res), r['r20'], k20[k], r['r1'], r['up'], r['dn'], r['n']))
print('\n31 行业 5日正中位:', r5[len(r5)//2]['ind'], round(r5[len(r5)//2]['r5'], 2))
print('5日正收益行业数:', sum(1 for r in res if r['r5'] > 0))
print('20日正收益行业数:', sum(1 for r in res if r['r20'] > 0))
