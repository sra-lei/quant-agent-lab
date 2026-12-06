import json
res = json.load(open('/home/ubuntu/zvt-home/sector_1119.json'))
res5 = sorted(res, key=lambda x: -x['r5'])
rank5 = {r['ind']: i + 1 for i, r in enumerate(res5)}
res20 = sorted(res, key=lambda x: -x['r20'])
rank20 = {r['ind']: i + 1 for i, r in enumerate(res20)}
for nm in ['计算机', '建筑装饰', '煤炭', '银行', '通信', '电子', '传媒', '机械设备', '食品饮料', '非银金融']:
    r = next((x for x in res if x['ind'] == nm), None)
    if r:
        print("%s\t5d %+.2f%% (#%d/31)\t20d %+.2f%% (#%d/31)\t1d %+.2f%%\t%d涨/%d跌" % (
            nm, r['r5'], rank5[nm], r['r20'], rank20[nm], r['r1'], r['up'], r['dn']))
print("\n5日榜:", [(r['ind'], round(r['r5'], 2)) for r in res5[:6]])
print("20日榜:", [(r['ind'], round(r['r20'], 2)) for r in res20[:6]])
