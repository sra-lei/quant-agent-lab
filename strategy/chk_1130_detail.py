import os, sqlite3, json, statistics
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True); cur = con.cursor()
m = sqlite3.connect(f'file:{META}?mode=ro', uri=True); mc = m.cursor()

# --- data quality today
T = '2026-11-30 00:00:00'
bad = cur.execute("""SELECT COUNT(*) FROM stock_1d_hfq_kdata WHERE timestamp=?
   AND NOT (high>=MAX(open,close) AND low<=MIN(open,close) AND low>0 AND close>0)""", (T,)).fetchone()[0]
zero = cur.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata WHERE timestamp=? AND volume<=0", (T,)).fetchone()[0]
print('OHLC异常:', bad, '| 零成交:', zero)

sec = {r['ind']: r for r in json.load(open(os.path.expanduser('~/zvt-home/sector_1130.json')))}
rank5 = {k: i+1 for i, k in enumerate(sorted(sec, key=lambda x: -sec[x]['r5']))}
rank1 = {k: i+1 for i, k in enumerate(sorted(sec, key=lambda x: -sec[x]['r1']))}

for code, buy in (('002124', 2.07), ('000521', 3.92)):
    rows = cur.execute("""SELECT substr(timestamp,1,10),open,high,low,close,volume,turnover
                          FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 70""", (code,)).fetchall()
    rows = rows[::-1]
    nm = mc.execute("SELECT name FROM stock WHERE code=?", (code,)).fetchone()
    ind = mc.execute("SELECT industry FROM stock_industry WHERE code=?", (code,)).fetchone()
    c = [r[4] for r in rows]; v = [r[5] for r in rows]
    ma = {n: sum(c[-n:])/n for n in (5,10,20,60) if len(c) >= n}
    vol5 = sum(v[-6:-1])/5
    d = lambda k: (c[-1]/c[-1-k]-1)*100
    print('\n==', code, nm[0] if nm else '?', '| 行业', ind[0] if ind else '?')
    print(' 今开%.2f 高%.2f 低%.2f 收%.2f 量%.0f万手 额%.2f亿' % (rows[-1][1], rows[-1][2], rows[-1][3], rows[-1][4], rows[-1][5]/1e6, (rows[-1][6] or 0)/1e8))
    print(' 均线:', {k: round(x,2) for k,x in ma.items()}, '| 量比%.2f' % (v[-1]/vol5))
    print(' 涨幅 1日%+.2f 3日%+.2f 5日%+.2f 10日%+.2f' % (d(1), d(3), d(5), d(10)))
    print(' 距买点%+.2f%% 二买点%.2f 前低?' % ((c[-1]/buy-1)*100, buy))
    print(' 近8日(日期,开高低收,量万手):')
    for r in rows[-8:]:
        print('  ', r[0], '%.2f %.2f %.2f %.2f' % (r[1], r[2], r[3], r[4]), '%.1f' % (r[5]/1e6))
    if ind and ind[0] in sec:
        s = sec[ind[0]]
        print(' 板块 %s: 单日%+.2f%%(第%d/31) 5日%+.2f%%(第%d/31) 20日%+.2f%% 涨%d/跌%d' % (
            ind[0], s['r1'], rank1[ind[0]], s['r5'], rank5[ind[0]], s['r20'], s['up'], s['dn']))
    # 20日高低
    hi20 = max(r[2] for r in rows[-21:-1]); lo20 = min(r[3] for r in rows[-21:-1])
    print(' 前20日区间: 高%.2f 低%.2f | 距20日高%+.2f%%' % (hi20, lo20, (c[-1]/hi20-1)*100))
con.close(); m.close()
