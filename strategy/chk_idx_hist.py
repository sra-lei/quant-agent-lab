import akshare as ak, pandas as pd, contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    h = ak.stock_zh_index_daily(symbol='sh000001')
h['date'] = pd.to_datetime(h['date']).dt.strftime('%Y-%m-%d')
print(h.tail(12)[['date','open','high','low','close']].to_string(index=False))
print('rows', len(h), 'last', h['date'].iloc[-1])
with contextlib.redirect_stdout(io.StringIO()):
    s = ak.stock_zh_index_daily(symbol='sz399006')
s['date'] = pd.to_datetime(s['date']).dt.strftime('%Y-%m-%d')
print(s.tail(6)[['date','close']].to_string(index=False))
