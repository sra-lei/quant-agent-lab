import json, os
res = json.load(open(os.path.expanduser('~/zvt-home/sector_1130.json')))
for want in ['食品饮料', '交通运输', '环保', '煤炭', '银行', '通信', '电子', '计算机', '电力设备']:
    for r in res:
        if r['ind'] == want:
            print("%-6s r1=%+6.2f%% r5=%+7.2f%% r20=%+7.2f%% up=%d dn=%d n=%d" % (
                r['ind'], r['r1'], r['r5'], r['r20'], r['up'], r['dn'], r['n']))
print("---")
r5 = sorted(res, key=lambda x: -x['r5']); r20 = sorted(res, key=lambda x: -x['r20'])
for i, r in enumerate(r5[:8]): print("5日 #%d %s %+0.2f" % (i+1, r['ind'], r['r5']))
for i, r in enumerate(r20[:6]): print("20日 #%d %s %+0.2f" % (i+1, r['ind'], r['r20']))
