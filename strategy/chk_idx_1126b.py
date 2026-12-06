import warnings, warnings as w
w.filterwarnings('ignore')
import akshare as ak, pandas as pd

idx = ak.stock_zh_index_spot_sina()
print('spot cols:', list(idx.columns))
for sym in ['sh000001','sz399001','sz399006','sh000016']:
    r = idx[idx['代码'].astype(str) == sym]
    if len(r):
        r = r.iloc[0]
        print(sym, {k: r[k] for k in ('名称','最新价','昨收','涨跌幅','成交额') if k in r.index})

for sym, nm in [('sh000001','上证'),('sz399001','深成'),('sz399006','创业板'),('sh000016','上证50')]:
    d = ak.stock_zh_index_daily(symbol=sym).tail(4)
    print(nm, [(str(pd.to_datetime(r['date']).date()), round(float(r['close']),2)) for _, r in d.iterrows()])
