import warnings; warnings.filterwarnings('ignore')
import akshare as ak, pandas as pd
d = ak.stock_zh_index_daily(symbol='sh000016')
d['date'] = pd.to_datetime(d['date'])
print(d.tail(4)[['date', 'close']].to_string())
cl = list(d['close'].astype(float))
print("n", len(cl), "last", cl[-1], "MA5", round(sum(cl[-5:])/5, 2), "MA20", round(sum(cl[-20:])/20, 2), "MA60", round(sum(cl[-60:])/60, 2))
