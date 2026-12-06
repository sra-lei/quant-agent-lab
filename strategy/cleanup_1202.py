import os, sqlite3
# 1) verify 300783 MA10
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(f'file:{db}?mode=ro', uri=True); cur = con.cursor()
for code in ('300783', '601088'):
    rows = cur.execute("select substr(timestamp,1,10),close from stock_1d_hfq_kdata where code=? order by timestamp desc limit 60", (code,)).fetchall()
    cs = [r[1] for r in rows]
    print(code, 'close', cs[0], 'MA5 %.2f MA10 %.2f MA20 %.2f' % (sum(cs[:5])/5, sum(cs[:10])/10, sum(cs[:20])/20))
con.close()
# 2) delete scan log
p = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/scan_1202.log')
before = os.path.getsize(p)/1e9
os.remove(p)
print('removed scan log %.2f GB -> exists=%s' % (before, os.path.exists(p)))
for q in ('detail_1202.log',):
    pp = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/' + q)
    if os.path.exists(pp):
        print('left', q, round(os.path.getsize(pp)/1e6, 1), 'MB')
