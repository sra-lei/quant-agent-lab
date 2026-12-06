#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""复核 + hfq→raw 换算：读 detail_YYYYMMDD.json（hfq 口径），
换算真实成交价，输出 保留 / 追高>10% / 破位 / 数据异常 四组。

用法: python3 recon_raw.py YYYYMMDD
"""
import json, os, sqlite3, sys
from datetime import datetime

DAY = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime('%Y%m%d')
ISO = "%s-%s-%s" % (DAY[:4], DAY[4:6], DAY[6:])
BASE = os.path.expanduser('~/zvt-home/data/em')
RAW = os.path.join(BASE, 'em_stock_1d_kdata.db')
HFQ = os.path.join(BASE, 'em_stock_1d_hfq_kdata.db')
DET = os.path.expanduser('~/zvt-home/detail_%s.json' % DAY)
OUTJ = os.path.expanduser('~/zvt-home/recon_%s.json' % DAY)

raw = sqlite3.connect('file:%s?mode=ro' % RAW, uri=True)
hfq = sqlite3.connect('file:%s?mode=ro' % HFQ, uri=True)


def eid_of(code):
    return ("stock_sh_%s" % code) if code.startswith('6') else ("stock_sz_%s" % code)


def closes(con, table, eid, n):
    return [r[0] for r in con.execute(
        f"SELECT close FROM {table} WHERE entity_id=? ORDER BY timestamp DESC LIMIT ?", (eid, n))]


det = json.load(open(DET))
groups = {'keep': [], 'chase': [], 'broken': [], 'bad': []}
for r in det:
    code = r['code']
    eid = eid_of(code)
    row = raw.execute("SELECT close, high, low, turnover, volume FROM stock_1d_kdata WHERE entity_id=? AND substr(timestamp,1,10)=?", (eid, ISO)).fetchone()
    hrow = hfq.execute("SELECT close FROM stock_1d_hfq_kdata WHERE entity_id=? AND substr(timestamp,1,10)=?", (eid, ISO)).fetchone()
    if not row or not hrow:
        groups['bad'].append({**r, 'reason': 'no_today_bar'}); continue
    rc, rh, rl, turn, vol = row
    hc = hrow[0]
    f = (rc / hc) if hc else 1.0            # hfq -> raw 因子
    buy = r.get('buy_low'); prev = r.get('prev_bi_di_low')
    if not buy:
        groups['bad'].append({**r, 'reason': 'no_buy_low'}); continue
    buy_raw = round(buy * f, 2)
    dist = round((rc / buy_raw - 1) * 100, 2)
    prev_raw = round(prev * f, 2) if prev else None
    hc_seq = closes(hfq, 'stock_1d_hfq_kdata', eid, 61)   # 含今日
    ma = {k: round(sum(hc_seq[:k]) / k * f, 2) for k in (5, 10, 20, 60) if len(hc_seq) >= k}
    hseq20 = [x * f for x in hc_seq[:20]]
    rec = dict(code=code, name=r.get('name'), strength=r.get('strength'), tag=r.get('tag'),
               trigger_date=r.get('trigger_date'), struct_raw=r.get('struct'),
               buy_raw=buy_raw, prev_low_raw=prev_raw, close=round(rc, 2), low=round(rl, 2),
               dist_pct=dist, stop_rule=buy_raw, stop_hard=round(min(prev_raw, buy_raw) * 0.98, 2) if prev_raw else round(buy_raw * 0.98, 2),
               ma=ma, hi20=round(max(hseq20), 2), lo20=round(min(hseq20), 2),
               turnover_yi=round((turn or 0) / 1e8, 2), vol=vol,
               broken_today=rc < buy_raw)
    # 结构标签（detail 的「破位」= 一买底，不是当日破位）
    rec['struct'] = {'破位': '一买底(跌破前低)', '二买': '二买', '类二买': '类二买'}.get(r.get('struct'), r.get('struct'))
    if rec['broken_today']:
        groups['broken'].append(rec)
    elif dist > 10:
        groups['chase'].append(rec)
    else:
        groups['keep'].append(rec)

for k in groups:
    groups[k].sort(key=lambda x: -(x.get('strength') or 0))
json.dump(groups, open(OUTJ, 'w'), ensure_ascii=False, indent=1)
print("DAY %s | 保留 %d / 追高>10%% %d / 破位 %d / 异常 %d" % (DAY, len(groups['keep']), len(groups['chase']), len(groups['broken']), len(groups['bad'])))
for k, title in (('keep', '保留'), ('chase', '追高>10%'), ('broken', '破位'), ('bad', '异常')):
    print("\n== %s ==" % title)
    for r in groups[k]:
        if k == 'bad':
            print("  %s %s %s" % (r['code'], r.get('name'), r.get('reason'))); continue
        print("  %s %s 力度%.4f 买点%.2f 收%.2f 距%+.2f%% 结构%s 触发%s 止损%.2f/硬%.2f MA20 %.2f 20日高%.2f 额%.2f亿"
              % (r['code'], r['name'], r['strength'] or 0, r['buy_raw'], r['close'], r['dist_pct'],
                 r['struct'], r['trigger_date'], r['stop_rule'], r['stop_hard'] or 0,
                 r['ma'].get(20, 0), r['hi20'], r['turnover_yi']))
