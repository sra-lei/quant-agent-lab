import sqlite3, os, statistics
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
meta = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(db); cur = con.cursor()
rows = cur.execute("""SELECT k.entity_id, k.open, k.high, k.low, k.close, p.close FROM stock_1d_hfq_kdata k
JOIN stock_1d_hfq_kdata p ON p.entity_id=k.entity_id AND p.timestamp='2026-11-26 00:00:00'
WHERE k.timestamp='2026-11-27 00:00:00'""").fetchall()
n=len(rows)
yang = sum(1 for r in rows if r[4]>r[1])
low_below = sum(1 for r in rows if r[3] < r[5])          # intraday low below prev close
recover = sum(1 for r in rows if r[3]<r[5] and r[4]>r[5])  # dipped then closed green
nearhigh = sum(1 for r in rows if r[4] >= r[2]*0.99)
limitup = sum(1 for r in rows if r[5] and r[4]/r[5]-1 >= 0.095)
print(f'n={n} 阳线={yang} ({yang/n:.0%}) 盘中破昨收={low_below} 其中收回={recover} 收在最高附近={nearhigh} 涨超9.5%={limitup}')
con.close()
# sector ranks
mc = sqlite3.connect(meta)
ind = dict(mc.execute("SELECT code, industry FROM stock_industry").fetchall())
mc.close()
agg={}
for eid,o,h,l,c,pc in rows:
    code = eid.split('_')[-1]; i = ind.get(code)
    if i and pc>0: agg.setdefault(i, []).append((c/pc-1)*100)
rank = sorted(((i, statistics.median(v)) for i,v in agg.items()), key=lambda x:-x[1])
for pos,(i,m) in enumerate(rank,1):
    if i in ('食品饮料','交通运输','银行','计算机','电子','通信'):
        print(f'{i}: 第{pos}/{len(rank)} 中位{m:+.2f}%')
print('total sectors:', len(rank))
