import sqlite3, os, json, statistics
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True); cur = con.cursor()
m = sqlite3.connect(f'file:{META}?mode=ro', uri=True); mc = m.cursor()
ind = {c: i for c, i in mc.execute("SELECT code, industry FROM stock_industry")}
name_map = {}
for tbl in ('stock', 'stock_meta'):
    try:
        for r in mc.execute(f"SELECT code,name FROM {tbl}"):
            if r[1]: name_map[r[0]] = r[1]
    except Exception:
        pass
det = {r['code']: r for r in json.load(open(os.path.expanduser('~/zvt-home/detail_20261202.json')))}
recon = {r['code']: r for r in json.load(open(os.path.expanduser('~/zvt-home/recon_20261202.json')))}
sec = {r['ind']: r for r in json.load(open(os.path.expanduser('~/zvt-home/sec_1202pm.json')))}
sec_sorted_r1 = sorted(sec.values(), key=lambda x: -x['r1'])
sec_sorted_r5 = sorted(sec.values(), key=lambda x: -x['r5'])
rank1 = {r['ind']: i+1 for i, r in enumerate(sec_sorted_r1)}
rank5 = {r['ind']: i+1 for i, r in enumerate(sec_sorted_r5)}

keep = [c for c, r in recon.items() if r['status'] == '保留']
keep.sort(key=lambda c: -recon[c]['strength'])
print("保留 %d 只" % len(keep))
out = []
for code in keep:
    eid = ('stock_sh_%s' % code) if code.startswith('6') else ('stock_sz_%s' % code)
    rows = cur.execute("""select substr(timestamp,1,10),open,close,high,low,volume,turnover
                          from stock_1d_hfq_kdata where code=? order by timestamp desc limit 70""", (code,)).fetchall()
    rows = rows[::-1]
    d = [x[0] for x in rows]; c_ = [x[2] for x in rows]; v_ = [x[5] for x in rows]; t_ = [x[6] for x in rows]
    o_, h_, l_ = [x[1] for x in rows], [x[3] for x in rows], [x[4] for x in rows]
    ma = {n: round(sum(c_[-n:]) / n, 2) for n in (5, 10, 20, 60) if len(c_) >= n}
    r1 = c_[-1]; 
    chg = {}
    for n in (1, 3, 5, 10, 20):
        if len(c_) > n: chg[n] = round((r1 / c_[-1-n] - 1) * 100, 2)
    hi20 = max(h_[-20:]); lo20 = min(l_[-20:])
    vol5 = sum(v_[-6:-1]) / 5
    ddt = det.get(code, {})
    buy = ddt.get('buy_low'); prevlow = ddt.get('prev_bi_di_low')
    rec = dict(code=code, name=name_map.get(code, ''), strength=round(recon[code]['strength'], 4),
               trigger=ddt.get('trigger_date'), buy=buy, prev_low=prevlow,
               close=round(r1, 2), chg1=chg.get(1), chg3=chg.get(3), chg5=chg.get(5),
               chg10=chg.get(10), chg20=chg.get(20),
               open=o_[-1], high=h_[-1], low=l_[-1], vol=v_[-1], turnover=round(t_[-1]/1e8, 2),
               volratio=round(v_[-1]/vol5, 2) if vol5 else None,
               ma=ma, hi20=hi20, lo20=lo20,
               to_hi20=round((hi20/r1-1)*100, 2), vs_ma20=round((r1/ma.get(20, r1)-1)*100, 2),
               struct=ddt.get('struct'), ind=ind.get(code),
               hard_stop=round(prevlow*0.98, 2) if prevlow else None,
               soft_stop=buy, dist=recon[code]['dist'])
    out.append(rec)
    print("\n%s %s 力度%.4f 触发%s" % (code, rec['name'], rec['strength'], rec['trigger']))
    print("  OHLC %.2f/%.2f/%.2f/%.2f 收%.2f 量比%.2f 成交%.2f亿" % (
        rec['open'], rec['high'], rec['low'], rec['close'], rec['close'], rec['volratio'] or 0, rec['turnover']))
    print("  买点 %.2f 前低 %s 硬止损 %s | 距入场 %+.2f%% 结构 %s" % (buy, prevlow, rec['hard_stop'], rec['dist'], rec['struct']))
    print("  MA5 %.2f MA10 %.2f MA20 %.2f MA60 %.2f | vsMA20 %+.2f%% 多头 %s" % (
        ma.get(5, 0), ma.get(10, 0), ma.get(20, 0), ma.get(60, 0), rec['vs_ma20'], ma.get(5,0) > ma.get(10,0) > ma.get(20,0) > ma.get(60,0)))
    print("  涨幅 1日%s 3日%s 5日%s 10日%s 20日%s | 20日高 %.2f(上方%+.2f%%) 低 %.2f" % (
        chg.get(1), chg.get(3), chg.get(5), chg.get(10), chg.get(20), hi20, rec['to_hi20'], lo20))
    s = sec.get(rec['ind'] or '', {})
    print("  板块 %s | 单日 %+.2f%%(#%s/31, 涨%d/跌%d) 5日 %+.2f%%(#%s) 20日 %+.2f%%" % (
        rec['ind'], s.get('r1', 0), rank1.get(rec['ind']), s.get('up', 0), s.get('dn', 0),
        s.get('r5', 0), rank5.get(rec['ind']), s.get('r20', 0)))
    print("  近6日收: %s 量: %s" % ([round(x, 2) for x in c_[-6:]], [round(x/1e4) for x in v_[-6:]]))
json.dump(out, open(os.path.expanduser('~/zvt-home/final_1202.json'), 'w'), ensure_ascii=False, indent=1)
con.close(); m.close()
