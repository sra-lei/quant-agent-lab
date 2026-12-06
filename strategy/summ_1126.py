import json, os
s = json.load(open(os.path.expanduser('~/zvt-home/sector_1126.json')))
r5 = sorted(s, key=lambda x: -x['r5']); r20 = sorted(s, key=lambda x: -x['r20']); r1 = sorted(s, key=lambda x: -x['r1'])
rank5 = {r['ind']: i+1 for i, r in enumerate(r5)}
rank20 = {r['ind']: i+1 for i, r in enumerate(r20)}
rank1 = {r['ind']: i+1 for i, r in enumerate(r1)}
for k in ['食品饮料', '煤炭', '基础化工', '社会服务', '银行', '医药生物']:
    d = [x for x in s if x['ind'] == k][0]
    print("%-6s r1 %+6.2f%% (第%d) r5 %+6.2f%% (第%d/31) r20 %+6.2f%% (第%d/31) 涨%d/跌%d n=%d" % (
        k, d['r1'], rank1[k], d['r5'], rank5[k], d['r20'], rank20[k], d['up'], d['dn'], d['n']))
print()
t = json.load(open(os.path.expanduser('~/zvt-home/track_1126.json')))
for o in t:
    print("%s %-5s buy %.2f close %.2f dist %+.2f%% chg %+.2f%% vr %.2f %s %s %s seq=%s low=%.2f high=%.2f" % (
        o['code'], o['name'], o['buy'], o['close'], o['dist'], o['chg'], o['vr'], o['ind'], o['struct'],
        o['trigger'], o['seq'], o['low'], o['high']))
