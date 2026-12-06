import warnings, json, os; warnings.filterwarnings('ignore')
import akshare as ak, pandas as pd

out = {}
spot = {}
try:
    idx = ak.stock_zh_index_spot_sina()
    for sym in ['sh000001', 'sz399001', 'sz399006', 'sh000016']:
        r = idx[idx['代码'].astype(str) == sym]
        if len(r):
            r = r.iloc[0]
            spot[sym] = (float(r['最新价']), float(r['昨收']), float(r['成交额']))
    print("spot ok", {k: (v[0], v[1]) for k, v in spot.items()})
except Exception as e:
    print("spot ERR", e)

for sym, nm in [('sh000001', '上证'), ('sz399001', '深成'), ('sz399006', '创业板'), ('sh000016', '上证50')]:
    try:
        d = ak.stock_zh_index_daily(symbol=sym)
        d['date'] = pd.to_datetime(d['date'])
        d = d.tail(80)
        last_date = str(d['date'].iloc[-1].date())
        cl = list(d['close'].astype(float))
        src = 'hist'
        if sym in spot:
            px = spot[sym][0]
            if px and abs(cl[-1] - px) > 0.01:
                if abs(cl[-1] / px - 1) < 0.002:
                    cl[-1] = px; src = 'hist(=spot)'
                else:
                    cl.append(px); src = 'hist+spot'
        ma5 = sum(cl[-5:]) / 5; ma10 = sum(cl[-10:]) / 10; ma20 = sum(cl[-20:]) / 20; ma60 = sum(cl[-60:]) / 60
        c = cl[-1]; prevc = cl[-2]
        rec = dict(sym=sym, name=nm, close=round(c, 2), chg=round((c / prevc - 1) * 100, 2),
                   ma5=round(ma5, 2), ma10=round(ma10, 2), ma20=round(ma20, 2), ma60=round(ma60, 2),
                   d5=round((c / ma5 - 1) * 100, 2), d10=round((c / ma10 - 1) * 100, 2),
                   d20=round((c / ma20 - 1) * 100, 2), d60=round((c / ma60 - 1) * 100, 2),
                   hist_last=last_date, src=src, seq5=[round(x, 2) for x in cl[-5:]])
        out[nm] = rec
        print(nm, rec)
    except Exception as e:
        print(nm, "ERR", e)

json.dump(out, open(os.path.expanduser('~/zvt-home/idx_1202pm.json'), 'w'), ensure_ascii=False)
print("done")
