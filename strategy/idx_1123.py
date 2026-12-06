import contextlib, io, json
import akshare as ak
import pandas as pd

out = {}
for code, nm in [('sh000001', '上证指数'), ('sz399001', '深证成指'), ('sz399006', '创业板指'), ('sh000016', '上证50')]:
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            h = ak.stock_zh_index_daily(symbol=code)
        h['date'] = pd.to_datetime(h['date']).dt.strftime('%Y-%m-%d')
        h = h.dropna(subset=['close'])
        r = h.iloc[-1]
        cl = list(h['close'])
        px = float(cl[-1])
        ma5 = sum(cl[-5:]) / 5; ma20 = sum(cl[-20:]) / 20; ma60 = sum(cl[-60:]) / 60
        chg = (px / cl[-2] - 1) * 100
        pe = (px / ma20 - 1) * 100
        p60 = (px / ma60 - 1) * 100
        print(f"{nm} {r['date']} {px:.2f} ({chg:+.2f}%) MA5={ma5:.2f} MA20={ma20:.2f}({pe:+.2f}%) MA60={ma60:.2f}({p60:+.2f}%) 上MA20={px>ma20} 上MA60={px>ma60} 上MA5={px>ma5}")
        print(f"   近6日: " + " ".join(f"{d}:{c:.2f}" for d, c in zip(h['date'].tail(6), h['close'].tail(6))))
        out[code] = {'name': nm, 'date': str(r['date']), 'close': px, 'chg': round(chg, 2),
                     'ma5': round(ma5, 2), 'ma20': round(ma20, 2), 'ma60': round(ma60, 2),
                     'above20': bool(px > ma20), 'above60': bool(px > ma60)}
    except Exception as e:
        print(nm, 'ERR', type(e).__name__, str(e)[:100])
json.dump(out, open('/home/ubuntu/zvt-home/idx_1123.json', 'w'), ensure_ascii=False)
