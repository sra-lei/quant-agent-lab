import sqlite3, os, warnings
warnings.filterwarnings('ignore')
import akshare as ak

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(DB)
cur = con.cursor()
D = '2026-11-24'
P = '2026-11-23'

rows = cur.execute("""select code, open, high, low, close, volume, turnover from stock_1d_hfq_kdata
                      where substr(timestamp,1,10)=?""", (D,)).fetchall()
prev = {r[0]: r[1] for r in cur.execute(
    "select code, close from stock_1d_hfq_kdata where substr(timestamp,1,10)=?", (P,)).fetchall()}
print("今日行数:", len(rows), "前一交易日行数:", len(prev))

bad = [r for r in rows if not (r[3] <= min(r[1], r[4]) + 1e-6 and r[2] >= max(r[1], r[4]) - 1e-6)]
print("OHLC 异常:", len(bad), bad[:5])

pct = []
up = down = flat = 0
limit_up = 0
for code, o, h, l, c, v, t in rows:
    pc = prev.get(code)
    if not pc or pc <= 0 or c <= 0:
        continue
    p = c / pc - 1
    pct.append((code, p))
    if p > 0.0005: up += 1
    elif p < -0.0005: down += 1
    else: flat += 1
    if p > 0.095: limit_up += 1
pct.sort(key=lambda x: x[1])
n = len(pct)
med = pct[n//2][1] if n else 0
print(f"涨跌: 涨{up} 跌{down} 平{flat} | 中位数 {med*100:.2f}% | 涨超5% {sum(1 for _,p in pct if p>0.05)} 跌超5% {sum(1 for _,p in pct if p<-0.05)} | 涨幅>9.5% {limit_up}")
turn_today = sum(r[6] for r in rows if r[6])
turn_prev = cur.execute("select sum(turnover) from stock_1d_hfq_kdata where substr(timestamp,1,10)=?", (P,)).fetchone()[0] or 0
print(f"成交额: 今日 {turn_today/1e8:.0f}亿 vs 前日 {turn_prev/1e8:.0f}亿 ({(turn_today/turn_prev-1)*100:+.1f}%)")

ma = {}
for code in prev.keys():
    rs = cur.execute("""select close from stock_1d_hfq_kdata where code=? and substr(timestamp,1,10)<=?
                        order by timestamp desc limit 61""", (code, D)).fetchall()
    if len(rs) >= 60:
        cl = [x[0] for x in rs]
        ma[code] = (sum(cl[:5])/5, sum(cl[:10])/10, sum(cl[:20])/20, sum(cl[:60])/60, cl[0])
a20 = sum(1 for c,(m5,m10,m20,m60,cc) in ma.items() if cc > m20)
a5 = sum(1 for c,(m5,m10,m20,m60,cc) in ma.items() if cc > m5)
print(f"站上MA20: {a20}/{len(ma)} ({a20/len(ma)*100:.1f}%) | 站上MA5: {a5}/{len(ma)} ({a5/len(ma)*100:.1f}%)")

try:
    idx = ak.stock_zh_index_spot_sina()
    for sym, nm in [('sh000001','上证'),('sz399001','深成'),('sz399006','创业板'),('sh000016','上证50')]:
        r = idx[idx['代码'] == sym]
        if len(r):
            r = r.iloc[0]
            print(f"{nm} {sym}: {r['最新价']} 前收 {r['昨收']} ({(float(r['最新价'])/float(r['昨收'])-1)*100:+.2f}%) 成交额 {float(r['成交额'])/1e8:.0f}亿")
    # 指数 MA20/MA60
    import datetime
    for sym, nm in [('sh000001','上证'),('sz399001','深成'),('sz399006','创业板')]:
        try:
            h = ak.stock_zh_index_daily(symbol=sym)
            h = h[h['date'].astype(str) <= D]
            cl = [float(x) for x in h['close'].tail(60)]
            spot = idx[idx['代码'] == sym]
            if len(spot):
                sc = float(spot.iloc[0]['最新价'])
                last_date = str(h['date'].iloc[-1])[:10]
                if last_date < D:
                    cl = cl[-59:] + [sc]
                    print(f"{nm} MA20 {sum(cl[-20:])/20:.2f} MA60 {sum(cl)/60:.2f} 现价 {sc} (hist末={last_date})")
                else:
                    print(f"{nm} MA20 {sum(cl[-20:])/20:.2f} MA60 {sum(cl)/60:.2f} 现价 {sc} (hist已含当日)")
        except Exception as e:
            print(nm, "MA ERR", e)
except Exception as e:
    print("index ERR", e)

print("\n=== 候选跟踪 (11-23 + 11-20 批次) ===")
for code, buy_low, name in [('002983',22.71,'芯瑞达'),('002533',9.92,'金杯电工'),('300783',16.02,'三只松鼠'),
                            ('002077',10.90,'大港股份'),('600301',43.03,'华锡有色'),
                            ('601083',13.34,'锦江航运'),('002452',9.34,'长高电气')]:
    r = cur.execute("select close, low, high, volume from stock_1d_hfq_kdata where code=? and substr(timestamp,1,10)=?", (code, D)).fetchone()
    pc = prev.get(code)
    if r:
        print(f"{code} {name}: close={r[0]} ({(r[0]/pc-1)*100:+.2f}%) buy_low={buy_low} dist={(r[0]/buy_low-1)*100:+.2f}% "
              f"{'破位' if r[0]<buy_low else ('追高>10%' if r[0]/buy_low-1>0.10 else '仍在区间')} 当日low={r[1]}")
    else:
        print(code, "今日无数据")
con.close()
