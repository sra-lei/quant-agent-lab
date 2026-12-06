import sqlite3, os
import akshare as ak
import pandas as pd
import contextlib, io

db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
print('=== 成交额环比(DB 4421只, 亿元) ===')
for d, t, n in cur.execute("""select substr(timestamp,1,10) d, sum(turnover)/1e8, count(*) from stock_1d_hfq_kdata
                              where substr(timestamp,1,10)>='2026-11-13' group by d order by d"""):
    print(d, round(t, 0), n)
con.close()

print('=== 指数 ===')
with contextlib.redirect_stdout(io.StringIO()):
    spot = ak.stock_zh_index_spot_sina()
sp = {r['代码']: r for _, r in spot.iterrows()}
for code, nm in [('sh000001', '上证指数'), ('sz399001', '深证成指'), ('sz399006', '创业板指'), ('sh000016', '上证50')]:
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            h = ak.stock_zh_index_daily(symbol=code)
        h['date'] = pd.to_datetime(h['date']).dt.strftime('%Y-%m-%d')
        h = h[h['date'] < '2026-11-20']
        cl = list(h['close'])
        last = sp[code]
        cl = cl + [float(last['最新价'])]
        ma20 = sum(cl[-20:]) / 20
        ma60 = sum(cl[-60:]) / 60
        px = float(last['最新价'])
        print(f"{nm} {px:.2f} ({float(last['涨跌幅']):+.2f}%) MA20={ma20:.2f} MA60={ma60:.2f} 站上MA20={px>ma20} 站上MA60={px>ma60}")
    except Exception as e:
        print(nm, 'ERR', type(e).__name__, str(e)[:80])
