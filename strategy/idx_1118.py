#!/usr/bin/env python3
import warnings, os, json
warnings.filterwarnings('ignore')
import akshare as ak

sym = {'sh000001': '上证指数', 'sz399001': '深证成指', 'sz399006': '创业板指'}
res = {}
for s, n in sym.items():
    try:
        df = ak.stock_zh_index_daily(symbol=s)
        df = df.tail(90).reset_index(drop=True)
        df['date'] = df['date'].astype(str).str[:10]
        last = df.iloc[-1]
        closes = df['close'].tolist()
        ma20 = sum(closes[-20:]) / 20
        ma60 = sum(closes[-60:]) / 60
        ma20_prev = sum(closes[-25:-5]) / 20
        chg = (closes[-1] / closes[-2] - 1) * 100
        low20 = min(closes[-21:-1]); low20_in = min(df['low'].tail(21).tolist()[:-1])
        print("%s %s 收 %.2f (%+.2f%%) | MA20 %.2f (距%+.2f%%) MA60 %.2f (距%+.2f%%) | MA20斜率5日 %+.2f%% | 20日收盘低 %.2f 盘中低 %.2f | 60日高 %.2f" % (
            n, last['date'], closes[-1], chg, ma20, (closes[-1] / ma20 - 1) * 100, ma60, (closes[-1] / ma60 - 1) * 100,
            (ma20 / ma20_prev - 1) * 100, low20, low20_in, max(closes[-60:])))
        res[s] = {'name': n, 'date': last['date'], 'close': closes[-1], 'chg': chg, 'ma20': ma20, 'ma60': ma60}
    except Exception as e:
        print(n, "FAIL", str(e)[:200])
json.dump(res, open(os.path.expanduser('~/zvt-home/idx_1118.json'), 'w'), ensure_ascii=False)
