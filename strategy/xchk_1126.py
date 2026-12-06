import warnings; warnings.filterwarnings('ignore')
import akshare as ak
for sym in ['sh600258', 'sh601088']:
    try:
        d = ak.stock_zh_a_daily(symbol=sym, start_date='20261117', end_date='20261126')
        print(sym)
        print(d.tail(6)[['date','open','high','low','close','volume']].to_string())
    except Exception as e:
        print(sym, 'ERR', e)
