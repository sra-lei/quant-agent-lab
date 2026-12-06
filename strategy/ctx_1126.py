import sqlite3, os, statistics, json, warnings
warnings.filterwarnings('ignore')
import akshare as ak, pandas as pd

base = os.path.expanduser('~/zvt-home/data/em')
kdb = os.path.join(base, 'em_stock_1d_hfq_kdata.db')
mdb = os.path.join(base, 'em_stock_meta.db')
D, P = '2026-11-26', '2026-11-25'

res = {}
# ---- 1. index
idx = ak.stock_zh_index_spot_sina()
spot = {}
for sym in ['sh000001', 'sz399001', 'sz399006', 'sh000016']:
    r = idx[idx['代码'].astype(str) == sym].iloc[0]
    spot[sym] = dict(px=float(r['最新价']), prev=float(r['昨收']), chg=float(r['涨跌幅']), to=float(r['成交额']))
idxs = {}
for sym, nm in [('sh000001', '上证'), ('sz399001', '深成'), ('sz399006', '创业板'), ('sh000016', '上证50')]:
    d = ak.stock_zh_index_daily(symbol=sym)
    d['date'] = pd.to_datetime(d['date'])
    last_date = str(d['date'].iloc[-1].date())
    cl = list(d['close'].astype(float))
    if last_date < D:
        cl.append(spot[sym]['px'])
    ma5, ma20, ma60 = sum(cl[-5:])/5, sum(cl[-20:])/20, sum(cl[-60:])/60
    c = cl[-1]
    idxs[nm] = dict(close=round(c, 2), chg=round((c/cl[-2]-1)*100, 2), ma5=round(ma5, 2),
                    ma20=round(ma20, 2), ma60=round(ma60, 2),
                    vs20=round((c/ma20-1)*100, 2), vs60=round((c/ma60-1)*100, 2),
                    spot_chg=spot[sym]['chg'], to=round(spot[sym]['to']/1e8))
res['index'] = idxs
print('INDEX', json.dumps(idxs, ensure_ascii=False))

# ---- 2. breadth / turnover from own DB
con = sqlite3.connect('file:%s?mode=ro' % kdb, uri=True)
cur = con.cursor()
def day_stats(day):
    rows = cur.execute("""select a.close/b.close-1, a.turnover, a.volume, b.volume
                          from stock_1d_hfq_kdata a join stock_1d_hfq_kdata b
                          on a.entity_id=b.entity_id and b.timestamp=?
                          where a.timestamp=?""", (day, day)).fetchall()
    chg = [r[0] for r in rows if r[0] is not None]
    up = sum(1 for x in chg if x > 0); dn = sum(1 for x in chg if x < 0)
    return dict(n=len(chg), up=up, dn=dn, flat=len(chg)-up-dn,
                med=round(statistics.median(chg)*100, 2),
                turnover_yi=round(sum(r[1] or 0 for r in rows)/1e8))
prev_day = cur.execute("select substr(timestamp,1,10) from stock_1d_hfq_kdata where timestamp<? order by timestamp desc limit 1", (D+' 00:00:00',)).fetchone()[0]
res['breadth_today'] = day_stats(D+' 00:00:00')
res['breadth_prev'] = day_stats(prev_day+' 00:00:00')
print('PREV TRADE DAY', prev_day)
print('BREADTH today', res['breadth_today'], 'prev', res['breadth_prev'])

# ---- 3. sector medians (申万一级 via stock_industry)
m = sqlite3.connect('file:%s?mode=ro' % mdb, uri=True)
ind_map = dict(m.execute("select code, industry from stock_industry").fetchall())
name_map = dict(m.execute("select code, name from stock").fetchall())
m.close()
rows = cur.execute("""select a.code, a.close/b.close-1, a.turnover from stock_1d_hfq_kdata a
 join stock_1d_hfq_kdata b on a.entity_id=b.entity_id and b.timestamp=?
 where a.timestamp=?""", (prev_day+' 00:00:00', D+' 00:00:00')).fetchall()
agg = {}
for c, chg, to in rows:
    ind = ind_map.get(c)
    if not ind or chg is None: continue
    agg.setdefault(ind, []).append(chg)
med = sorted(((statistics.median(v)*100, ind, len(v)) for ind, v in agg.items() if len(v) >= 5), reverse=True)
res['sector_top'] = [(i, round(x, 2), n) for x, i, n in med[:5]]
res['sector_bottom'] = [(i, round(x, 2), n) for x, i, n in med[-5:]]
res['hw_median'] = round(statistics.median(agg.get('环保', [0]))*100, 2)
rank = [i for _, i, _ in med].index('环保') + 1 if '环保' in agg else None
res['hw_rank'] = f'{rank}/{len(med)}'
print('SECTOR top', res['sector_top'])
print('SECTOR bottom', res['sector_bottom'])
print('环保 median', res['hw_median'], 'rank', res['hw_rank'])

# ---- 4. candidate detail
code = '301265'
eid = 'stock_sz_%s' % code
rows = cur.execute("""select substr(timestamp,1,10), open, high, low, close, volume, turnover
                      from stock_1d_hfq_kdata where entity_id=? order by timestamp desc limit 130""", (eid,)).fetchall()[::-1]
closes = [r[4] for r in rows]; vols = [r[5] for r in rows]
ma = {f'ma{n}': round(sum(closes[-n:])/n, 2) for n in (5, 10, 20, 60) if len(closes) >= n}
last = rows[-1]
res['cand'] = dict(code=code, name=name_map.get(code), entity=eid,
                   close=last[4], open=last[1], high=last[2], low=last[3],
                   pct=round((last[4]/rows[-2][4]-1)*100, 2),
                   ma=ma, bull=ma['ma5'] > ma['ma10'] > ma['ma20'],
                   vol_ratio=round(vols[-1]/(sum(vols[-6:-1])/5), 2),
                   turnover_yi=round((last[6] or 0)/1e8, 2),
                   bars=len(rows), industry=ind_map.get(code),
                   sector_med=res['hw_median'], sector_rank=res['hw_rank'])
print('CAND', json.dumps(res['cand'], ensure_ascii=False))
# 5/10-day context of the sector and stock
res['cand']['ret5'] = round((closes[-1]/closes[-6]-1)*100, 2)
res['cand']['ret10'] = round((closes[-1]/closes[-11]-1)*100, 2)
print('ret5/10', res['cand']['ret5'], res['cand']['ret10'])
con.close()
json.dump(res, open(os.path.expanduser('~/zvt-home/ctx_1126.json'), 'w'), ensure_ascii=False, indent=1)
print('saved ctx_1126.json')
