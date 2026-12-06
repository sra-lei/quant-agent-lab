import json, os, sqlite3, statistics
base = os.path.expanduser('~/zvt-home')
sec = json.load(open(base + '/sector_1125.json'))
tr = json.load(open(base + '/track_1125.json'))
d = {r['ind']: r for r in sec}
r5 = sorted(sec, key=lambda x: -x['r5']); r20 = sorted(sec, key=lambda x: -x['r20'])
for i, r in enumerate(r5): r['rk5'] = i + 1
for i, r in enumerate(r20): r['rk20'] = i + 1
print('== 关注行业（5日/20日排名、涨幅、单日）==')
for k in ['基础化工', '食品饮料', '社会服务', '电力设备', '电子', '国防军工', '家用电器', '银行']:
    r = d.get(k)
    if r: print('%-6s rk5=%2d r5=%+6.2f%% rk20=%2d r20=%+6.2f%% r1=%+5.2f%% 涨%d/跌%d n=%d' % (
        k, r['rk5'], r['r5'], r['rk20'], r['r20'], r['r1'], r['up'], r['dn'], r['n']))
print('\n== 组合板块共振判定（11-24 候选所在行业）==')
for k in ['基础化工', '食品饮料', '社会服务']:
    r = d.get(k)
    if r: print(k, '5日排名%d/31' % r['rk5'], '20日排名%d/31' % r['rk20'], '5日%+.2f%%' % r['r5'])
print('\n== 跟踪明细 ==')
for o in tr:
    print(o['code'], o['name'], '买点%.2f' % o['buy'], '现价%.2f' % o['close'], '距%+.2f%%' % o['dist'],
          '单日%+.2f%%' % o['chg'], '量比%.2f' % o['vr'], o['ind'], o['struct'], o['trigger'],
          '破位' if o['broken'] else ('失效' if o['dist'] > 10 else '有效'))
