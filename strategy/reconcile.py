#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对 detail_report.py 的输出做 reconcile：
detail_report 的 close 可能取到 T-1（factor_df 最后一根 fenxing_power 为 NaN 被 dropna 丢掉），
所以现价一律回库查当日 close，重算 dist_pct / stop / broken，并分组输出。

用法: python3 reconcile.py [YYYYMMDD]   (缺省今天)
输出: ~/zvt-home/final_YYYYMMDD.json
"""
import os, sys, json, sqlite3
from datetime import datetime

D = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime('%Y%m%d')
TS = "%s-%s-%s 00:00:00" % (D[:4], D[4:6], D[6:8])
ROOT = os.path.expanduser('~/zvt-home')
DETAIL = os.path.join(ROOT, 'detail_%s.json' % D)
OUT = os.path.join(ROOT, 'final_%s.json' % D)
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')

det = json.load(open(DETAIL))
con = sqlite3.connect(DB)
cur = con.cursor()
mcon = sqlite3.connect(META)
names = {r[0]: r[1] for r in mcon.execute("SELECT code, name FROM stock")}
mcon.close()

groups = {'keep': [], 'broken': [], 'chase': [], 'error': []}
for r in det:
    code = r.get('code')
    row = cur.execute("""SELECT close, timestamp FROM stock_1d_hfq_kdata
                         WHERE code=? AND timestamp=? """, (code, TS)).fetchone()
    today_close = None
    if row:
        today_close = float(row[0])
    else:
        back = cur.execute("""SELECT close, timestamp FROM stock_1d_hfq_kdata
                              WHERE code=? AND timestamp<=? ORDER BY timestamp DESC LIMIT 1""",
                           (code, TS)).fetchone()
        if back:
            today_close = float(back[0])
    rec = {
        'code': code,
        'name': r.get('name') or names.get(code, ''),
        'strength': r.get('strength'),
        'trigger_date': r.get('trigger_date'),
        'buy_low': r.get('buy_low'),
        'today_close': today_close,
        'struct': r.get('struct'),
        'err': r.get('err'),
    }
    if today_close is None or not r.get('buy_low'):
        rec['status'] = '异常'
        groups['error'].append(rec)
        continue
    rec['dist_pct'] = round((today_close / rec['buy_low'] - 1) * 100, 2)
    rec['stop'] = round(rec['buy_low'] * 0.98, 2)
    if today_close < rec['buy_low']:
        rec['status'] = '破位'
        groups['broken'].append(rec)
    elif rec['dist_pct'] > 10:
        rec['status'] = '追高'
        groups['chase'].append(rec)
    else:
        rec['status'] = '保留'
        groups['keep'].append(rec)

con.close()
for k in groups:
    groups[k].sort(key=lambda x: -(x.get('strength') or 0))
json.dump(groups, open(OUT, 'w'), ensure_ascii=False, indent=1)

print("=" * 78)
print("日期 %s  共 %d 条 | 保留 %d / 破位 %d / 追高 %d / 异常 %d" % (
    D, len(det), len(groups['keep']), len(groups['broken']),
    len(groups['chase']), len(groups['error'])))
for k, title in [('keep', '保留'), ('broken', '破位'), ('chase', '追高'), ('error', '异常')]:
    if not groups[k]:
        continue
    print("\n--- %s (%d) ---" % (title, len(groups[k])))
    for r in groups[k]:
        print("%s %-6s 力度=%.4f 现价=%s 二买点=%s 距入场=%s%% 结构=%s 触发=%s %s" % (
            r['code'], r['name'], r.get('strength') or 0, r.get('today_close'),
            r.get('buy_low'), r.get('dist_pct'), r.get('struct'), r.get('trigger_date'),
            r.get('err') or ''))
print("\nWROTE", OUT)
