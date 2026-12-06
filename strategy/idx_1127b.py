import akshare as ak
import pandas as pd
spot = ak.stock_zh_index_spot_sina().set_index('代码')
for sym, name in [('sh000001','上证指数'), ('sz399001','深证成指'), ('sz399006','创业板指'), ('sh000300','沪深300')]:
    h = ak.stock_zh_index_daily(symbol=sym)
    h['date'] = h['date'].astype(str)
    last = h['date'].iloc[-1]
    px = float(spot.loc[sym, '最新价'])
    pc = float(spot.loc[sym, '昨收'])
    if last < '2026-11-27':
        h = pd.concat([h, pd.DataFrame([{'date':'2026-11-27','open':pc,'high':px,'low':pc,'close':px,'volume':0}])], ignore_index=True)
        note = 'appended spot'
    else:
        note = 'hist already has today; hist close=%.2f spot=%.2f' % (h['close'].iloc[-1], px)
    c = h['close'].tolist()
    ma5, ma10, ma20, ma60 = [sum(c[-n:])/n for n in (5,10,20,60)]
    cur = c[-1]
    print(f'{name} {sym}: close={cur:.2f} last_hist={last} ({note}) MA5={ma5:.2f} MA10={ma10:.2f} MA20={ma20:.2f} MA60={ma60:.2f} | vsMA20 {(cur/ma20-1)*100:+.2f}% vsMA60 {(cur/ma60-1)*100:+.2f}%')
print('spot chg:', [(s, round(float(spot.loc[s,'涨跌幅']),2), round(float(spot.loc[s,'成交额'])/1e8,0)) for s in ['sh000001','sz399001','sz399006','sh000300','sh000905','sh000852']])
