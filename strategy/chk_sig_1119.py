import os, sqlite3, statistics
SIG = os.path.expanduser('~/zvt-home/trade_signals.db')
KD = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
DATE = '2026-11-19'

con = sqlite3.connect(SIG)
print("== daily_signals 2026-11-19 ==")
rows = con.execute("""select stock_code, strength, current_price, pct_3d, amplitude, main_tag, signal_source
                      from daily_signals where trade_date=? order by strength desc""", (DATE,)).fetchall()
for r in rows:
    print(r)
print("count:", len(rows))

print("\n== 近15个交易日信号数 & 力度中位数 ==")
hist = con.execute("""select trade_date, count(*), round(avg(strength),4), round(max(strength),4)
                      from daily_signals group by trade_date order by trade_date desc limit 15""").fetchall()
for h in hist:
    print(h)

print("\n== 这些票历史出现次数(近30日) ==")
for r in rows:
    n = con.execute("""select count(*), min(trade_date) from daily_signals
                       where stock_code=? and trade_date<? """, (r[0], DATE)).fetchone()
    print(r[0], "历史出现:", n[0], "最早:", n[1])
con.close()

print("\n== 当日K线核对 ==")
k = sqlite3.connect(KD)
for code, bl in [('300983', 34.55), ('600258', 12.53), ('600801', 24.70), ('600312', 20.44)]:
    r = k.execute("""select open, close, high, low, volume from stock_1d_hfq_kdata
                     where code=? and timestamp=?""", (code, DATE + ' 00:00:00')).fetchone()
    prev = k.execute("""select close from stock_1d_hfq_kdata where code=? and timestamp<'2026-11-19'
                        order by timestamp desc limit 1""", (code,)).fetchone()
    o, c, h, l, v = r
    chg = (c / prev[0] - 1) * 100
    print("%s 开%.2f 收%.2f 高%.2f 低%.2f 量%.0f 涨跌%+.2f%% | 二买点%.2f 距入场%+.2f%% 收在二买下=%s 今低破二买点=%s"
          % (code, o, c, h, l, v, chg, bl, (c / bl - 1) * 100, c < bl, l < bl))
    # 近10日
    hist10 = k.execute("""select timestamp, close, low from stock_1d_hfq_kdata where code=?
                          order by timestamp desc limit 8""", (code,)).fetchall()
    print("   ", [(t[:10], round(cc, 2), round(ll, 2)) for t, cc, ll in reversed(hist10)])
k.close()
