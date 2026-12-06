import warnings; warnings.filterwarnings('ignore')
import os, sqlite3, statistics, json
KD = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
M = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
DATE = '2026-11-19'

con = sqlite3.connect(KD)
dates = [r[0][:10] for r in con.execute("select distinct timestamp from stock_1d_hfq_kdata order by timestamp desc limit 7")]
print("最近交易日:", dates)
cur, prev = dates[0], dates[1]

rows = con.execute("""select t.code, t.close, t.turnover, y.close from stock_1d_hfq_kdata t
                      join stock_1d_hfq_kdata y on y.entity_id=t.entity_id and substr(y.timestamp,1,10)=?
                      where substr(t.timestamp,1,10)=?""", (prev, cur)).fetchall()
print("配对股票数:", len(rows))
pct = [(c/p-1)*100 for code, c, a, p in rows if p]
up = sum(1 for x in pct if x > 0); dn = sum(1 for x in pct if x < 0); fl = len(pct)-up-dn
turn_today = sum(r[2] for r in rows) / 1e8
yrows = con.execute("""select sum(turnover) from stock_1d_hfq_kdata where substr(timestamp,1,10)=?""", (prev,)).fetchone()[0]
print("涨/跌/平:", up, dn, fl, "| 中位数 %.2f%% 均值 %.2f%%" % (statistics.median(pct), sum(pct)/len(pct)))
print("成交额: 今日 %.0f亿 / 昨日 %.0f亿 (环比 %+.1f%%)" % (turn_today, yrows/1e8, (turn_today/(yrows/1e8)-1)*100))
print("涨停(>=9.8%%): %d | 跌停(<=-9.8%%): %d | 涨幅>=5%%: %d | 跌幅<=-5%%: %d"
      % (sum(1 for x in pct if x >= 9.8), sum(1 for x in pct if x <= -9.8),
         sum(1 for x in pct if x >= 5), sum(1 for x in pct if x <= -5)))

# 板块：等权
mdb = sqlite3.connect(M)
ind = {r[0]: r[1] for r in mdb.execute("select code, main_tag from stock_industry")}
mdb.close()

by = {}
for code, c, a, p in rows:
    tag = ind.get(code)
    if not tag or not p:
        continue
    by.setdefault(tag, []).append((c/p-1)*100)
sec = sorted(((t, sum(v)/len(v), len(v)) for t, v in by.items()), key=lambda x: -x[1])
print("\n31 行业今日(等权) 前6:")
for t, r, n in sec[:6]:
    print("  %-6s %+.2f%% (n=%d)" % (t, r, n))
print("后6:")
for t, r, n in sec[-6:]:
    print("  %-6s %+.2f%% (n=%d)" % (t, r, n))
print("行业中位数: %+.2f%% | 上涨行业 %d/31" % (statistics.median([x[1] for x in sec]), sum(1 for x in sec if x[1] > 0)))

rank = {t: i+1 for i, (t, _, _) in enumerate(sec)}
for c in ['600258', '600312', '300983', '600801']:
    t = ind.get(c)
    print("  %s 行业=%s 今日排名 %s/31 (%+.2f%%)" % (c, t, rank.get(t), dict((x[0], x[1]) for x in sec).get(t, 0)))

# 5日行业涨幅
d5 = dates[4] if len(dates) > 4 else dates[-1]
r5 = con.execute("""select t.code, t.close, y.close from stock_1d_hfq_kdata t
                    join stock_1d_hfq_kdata y on y.entity_id=t.entity_id and substr(y.timestamp,1,10)=?
                    where substr(t.timestamp,1,10)=?""", (d5, cur)).fetchall()
by5 = {}
for code, c, p in r5:
    tag = ind.get(code)
    if not tag or not p:
        continue
    by5.setdefault(tag, []).append((c/p-1)*100)
sec5 = sorted(((t, sum(v)/len(v)) for t, v in by5.items()), key=lambda x: -x[1])
print("\n5日(%s→%s) 行业前6 / 后3:" % (d5, cur))
for t, r in sec5[:6]:
    print("  %-6s %+.2f%%" % (t, r))
for t, r in sec5[-3:]:
    print("  %-6s %+.2f%%" % (t, r))
print("\nSECTOR5=" + json.dumps({t: round(r, 2) for t, r in sec5}, ensure_ascii=False))
print("SECTOR1=" + json.dumps({t: round(r, 2) for t, r in sec}, ensure_ascii=False))
con.close()
