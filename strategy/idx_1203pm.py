import warnings, json, os; warnings.filterwarnings('ignore')
import akshare as ak, pandas as pd

spot = {}
idx = ak.stock_zh_index_spot_sina()
for sym in ['sh000001', 'sz399001', 'sz399006', 'sh000016']:
    r = idx[idx['代码'].astype(str) == sym].iloc[0]
    spot[sym] = (float(r['最新价']), float(r['昨收']))

out = {}
for sym, nm in [('sh000001', '上证'), ('sz399001', '深成'), ('sz399006', '创业板'), ('sh000016', '上证50')]:
    d = ak.stock_zh_index_daily(symbol=sym)
    d['date'] = pd.to_datetime(d['date']).dt.strftime('%Y-%m-%d')
    d = d[d['date'] < '2026-12-02']          # 丢掉滞后/重复的末两根
    cl = [float(x) for x in d['close']]
    px, pc = spot[sym]
    cl += [pc, px]                            # 12-02 昨收 + 12-03 最新
    ma5, ma10, ma20, ma60 = (sum(cl[-n:]) / n for n in (5, 10, 20, 60))
    rec = dict(name=nm, close=round(px, 2), chg=round((px / pc - 1) * 100, 2),
               ma5=round(ma5, 2), ma10=round(ma10, 2), ma20=round(ma20, 2), ma60=round(ma60, 2),
               d20=round((px / ma20 - 1) * 100, 2), d60=round((px / ma60 - 1) * 100, 2),
               hist_end=d['date'].iloc[-1])
    out[nm] = rec
    print(nm, rec)
json.dump(out, open(os.path.expanduser('~/zvt-home/idx_20261203.json'), 'w'), ensure_ascii=False)
