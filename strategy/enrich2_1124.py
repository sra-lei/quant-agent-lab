import sqlite3, os, statistics
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(DB); cur = con.cursor()
con.execute("ATTACH DATABASE ? AS m", (META,))
D, P = '2026-11-24', '2026-11-23'

codes = [('002226','江南化工',4.92),('603170','宝立食品',13.04),('600258','首旅酒店',12.53),
         ('000729','燕京啤酒',11.30),('600312','平高电气',20.44)]

ind = {}
for code, sv in con.execute("select code, industry from m.stock_industry"):
    ind[code] = sv
print("行业映射:", len(ind), "只")

for code, nm, blow in codes:
    rs = cur.execute("""select close, high, low, volume from stock_1d_hfq_kdata
                        where code=? and substr(timestamp,1,10)<=? order by timestamp desc limit 61""",
                     (code, D)).fetchall()
    cl = [r[0] for r in rs]
    c, pc = cl[0], cl[1]
    ma5, ma10, ma20, ma60 = sum(cl[:5])/5, sum(cl[:10])/10, sum(cl[:20])/20, sum(cl[:60])/60
    vol5 = sum(r[3] for r in rs[1:6])/5
    sec = ind.get(code, '?')
    print(f"{code} {nm} | 行业={sec} | close={c} 今日{(c/pc-1)*100:+.2f}% 5日{(c/cl[5]-1)*100:+.2f}% 20日{(c/cl[20]-1)*100:+.2f}%")
    print(f"   MA5={ma5:.2f} MA10={ma10:.2f} MA20={ma20:.2f} MA60={ma60:.2f} | 多头={ma5>ma10>ma20} 站MA60={c>ma60} | 量比={rs[0][3]/vol5 if vol5 else 0:.2f} | 二买点={blow} 距={(c/blow-1)*100:+.2f}% | 今高{rs[0][1]} 今低{rs[0][2]}")

rows = cur.execute("""select a.code, a.close, b.close from stock_1d_hfq_kdata a
                      join stock_1d_hfq_kdata b on a.code=b.code and substr(b.timestamp,1,10)=?
                      where substr(a.timestamp,1,10)=?""", (P, D)).fetchall()
sec_ret = {}
for code, c, pc in rows:
    if not pc: continue
    s = ind.get(code)
    if not s: continue
    sec_ret.setdefault(s, []).append(c/pc-1)
stat = sorted(((s, statistics.median(v), len(v)) for s, v in sec_ret.items() if len(v) >= 5), key=lambda x: -x[1])
print("\n申万一级 今日中位涨幅 前8:")
for s, mm, n in stat[:8]: print(f"  {s} {mm*100:+.2f}% ({n}只)")
print("后5:")
for s, mm, n in stat[-5:]: print(f"  {s} {mm*100:+.2f}% ({n}只)")
rank = {s: i+1 for i, (s, mm, n) in enumerate(stat)}
print("\n候选所在行业:")
for code, nm, _ in codes:
    s = ind.get(code, '?')
    if s in sec_ret:
        print(f"  {code} {nm} {s}: 中位{statistics.median(sec_ret[s])*100:+.2f}% 排名 {rank[s]}/{len(stat)}")
    else:
        print(f"  {code} {nm} {s}: 无映射")
con.close()
