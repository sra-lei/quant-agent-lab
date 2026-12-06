import json, os, sqlite3, statistics

DAY = '20261204'
ISO = '2026-12-04'
BASE = os.path.expanduser('~/zvt-home/data/em')
recon = json.load(open(os.path.expanduser('~/zvt-home/recon_%s.json' % DAY)))
raw = sqlite3.connect(os.path.join(BASE, 'em_stock_1d_kdata.db'))
meta = sqlite3.connect(os.path.join(BASE, 'em_stock_meta.db'))

prev = dict(raw.execute("SELECT entity_id, close FROM stock_1d_kdata WHERE timestamp='2026-12-03 00:00:00'"))
ind = {}
for code, industry in meta.execute("SELECT code, industry FROM stock_industry"):
    ind[code] = industry


def eid(code):
    return ('stock_sh_%s' if code.startswith('6') else 'stock_sz_%s') % code


rows = []
for g, lst in (('keep', recon['keep']), ('chase', recon['chase']), ('broken', recon['broken'])):
    for r in lst:
        p = prev.get(eid(r['code']))
        r['chg_today'] = round((r['close'] / p - 1) * 100, 2) if p else None
        r['industry'] = ind.get(r['code'], '')
        r['group'] = g
        rows.append(r)

info = {r['code']: r for r in rows}
json.dump(info, open(os.path.expanduser('~/zvt-home/final_%s.json' % DAY), 'w'), ensure_ascii=False, indent=1)

# sector medians for context
by = {}
for c, i in ind.items():
    pass
print("merged", len(rows))
for r in sorted(recon['keep'], key=lambda x: -(x.get('strength') or 0))[:10]:
    x = info[r['code']]
    print("%s %s 力度%.4f 买点%.2f 收%.2f 距%+.2f%% 今日%+.2f%% %s %s 触发%s"
          % (r['code'], r['name'], r['strength'], r['buy_raw'], r['close'], r['dist_pct'],
             x['chg_today'], r['struct'], r['industry'], r['trigger_date']))
