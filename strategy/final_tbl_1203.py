import json, os, sqlite3

BASE = os.path.expanduser('~/zvt-home/data/em')
raw = sqlite3.connect('file:%s?mode=ro' % os.path.join(BASE, 'em_stock_1d_kdata.db'), uri=True)
meta = sqlite3.connect('file:%s?mode=ro' % os.path.join(BASE, 'em_stock_meta.db'), uri=True)
rec = json.load(open(os.path.expanduser('~/zvt-home/recon_20261203.json')))['keep']
sec = {d['ind']: d for d in json.load(open(os.path.expanduser('~/zvt-home/sec_20261203.json')))}


def eid_of(c):
    return ('stock_sh_%s' % c) if c.startswith('6') else ('stock_sz_%s' % c)


def name_of(c):
    r = meta.execute("SELECT name FROM stock WHERE code=?", (c,)).fetchone()
    return r[0] if r else ''


def ind_of(c):
    r = meta.execute("SELECT industry FROM stock_industry WHERE code=?", (c,)).fetchone()
    return r[0] if r else ''


print(f"{'代码':<7}{'名称':<9}{'力度':>7}{'买点':>7}{'今收':>7}{'距入场':>8}{'今日':>7}{'结构':<16}{'触发':<11}{'5日':>7}{'20日高':>8}{'空间':>7}{'额亿':>6}{'板块':<8}{'板块1日':>7}{'板块5日':>7}")
rows = []
for r in rec:
    c = r['code']
    eid = eid_of(c)
    hist = [x[0] for x in raw.execute("SELECT close FROM stock_1d_kdata WHERE entity_id=? ORDER BY timestamp DESC LIMIT 22", (eid,))]
    prev = hist[1]
    chg = (hist[0] / prev - 1) * 100
    r5 = (hist[0] / hist[5] - 1) * 100 if len(hist) > 5 else None
    nm = name_of(c) or r.get('name') or ''
    ind = ind_of(c)
    s = sec.get(ind, {})
    hard = r['stop_hard'] if (r['stop_hard'] and r['stop_hard'] < r['buy_raw']) else round(r['buy_raw'] * 0.98, 2)
    space = (r['hi20'] / r['close'] - 1) * 100
    r.update(name=nm, ind=ind, chg_today=round(chg, 2), r5=round(r5, 2) if r5 is not None else None,
             hard_stop=hard, space_pct=round(space, 2),
             sec1=s.get('r1'), sec5=s.get('r5'))
    rows.append(r)
    print(f"{c:<7}{nm:<9}{r['strength']:>7.4f}{r['buy_raw']:>7.2f}{r['close']:>7.2f}{r['dist_pct']:>+7.2f}%{chg:>+6.2f}%{r['struct']:<16}{r['trigger_date']:<11}"
          f"{r5 if r5 is not None else 0:>+6.2f}%{r['hi20']:>8.2f}{space:>+6.1f}%{r['turnover_yi']:>6.2f}{ind:<8}{(s.get('r1') or 0):>+6.2f}%{(s.get('r5') or 0):>+6.2f}%")
json.dump(rows, open(os.path.expanduser('~/zvt-home/final_20261203.json'), 'w'), ensure_ascii=False, indent=1)
print("\n-- 抽查原始K线 --")
for c in ('600223', '301089', '300824'):
    eid = eid_of(c)
    print(c, [(x[0][:10], x[1], x[2]) for x in raw.execute("SELECT timestamp, open, close FROM stock_1d_kdata WHERE entity_id=? ORDER BY timestamp DESC LIMIT 5", (eid,))][::-1])
    lo = raw.execute("SELECT timestamp, low FROM stock_1d_kdata WHERE entity_id=? ORDER BY timestamp DESC LIMIT 5", (eid,)).fetchall()
    print('   lows:', [(x[0][:10], x[0], x[1]) for x in lo][::-1])
