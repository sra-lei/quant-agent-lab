import os, sqlite3, json
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True); cur = con.cursor()
m = sqlite3.connect(f'file:{META}?mode=ro', uri=True); mc = m.cursor()
ind = {c: i for c, i in mc.execute("SELECT code, industry FROM stock_industry")}
pool = {'301265': ('华新科技', 22.40, '2026-11-25', '二买'),
        '601088': ('中国神华', 49.80, '2026-11-17', '类二买'),
        '600519': ('贵州茅台', 1420.00, '2026-11-24', '类二买')}
for code, (nm, buy, td, st) in pool.items():
    h = cur.execute("SELECT timestamp,close,high,low,volume,turnover FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 61", (code,)).fetchall()
    cl = [x[1] for x in h]
    c = cl[0]
    ma = {n: sum(cl[:n]) / n for n in (5, 10, 20, 60)}
    r3 = (c / cl[3] - 1) * 100
    r5 = (c / cl[5] - 1) * 100
    vr = h[0][4] / (sum(x[4] for x in h[1:6]) / 5)
    print(f"{code} {nm} [{st}] 触发{td} 买点{buy}")
    print(f"  收{c:.2f} 高{h[0][2]:.2f} 低{h[0][3]:.2f} 量比{vr:.2f} 额{h[0][5]/1e8:.2f}亿 行业{ind.get(code,'?')}")
    print(f"  MA5 {ma[5]:.2f} MA10 {ma[10]:.2f} MA20 {ma[20]:.2f} MA60 {ma[60]:.2f}")
    print(f"  距买点 {(c/buy-1)*100:+.2f}% | 3日 {r3:+.2f}% 5日 {r5:+.2f}% | MA5>MA10 {ma[5]>ma[10]} >MA20 {ma[10]>ma[20]} >MA60 {ma[20]>ma[60]} | 站上MA20 {c>ma[20]}")
    print(f"  近5日收盘 {[round(x,2) for x in reversed(cl[:5])]}")
con.close(); m.close()
