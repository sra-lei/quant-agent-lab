import os, sqlite3
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
TS = '2026-11-19 00:00:00'
con = sqlite3.connect(DB)
q = """select count(*),
 sum(case when high < max(open,close) or low > min(open,close) or low<=0 or volume<=0 then 1 else 0 end)
 from stock_1d_hfq_kdata where timestamp=?"""
print("today rows / illegal:", con.execute(q, (TS,)).fetchone())
# 涨跌家数
prev = '2026-11-18 00:00:00'
rows = con.execute("""
 select t.code, t.close, y.close from stock_1d_hfq_kdata t
 join stock_1d_hfq_kdata y on y.entity_id=t.entity_id and y.timestamp=?
 where t.timestamp=?""", (prev, TS)).fetchall()
up = sum(1 for _, c, p in rows if p and c > p)
dn = sum(1 for _, c, p in rows if p and c < p)
fl = sum(1 for _, c, p in rows if p and c == p)
print("paired:", len(rows), "up:", up, "down:", dn, "flat:", fl)
chg = sorted(((c / p - 1) * 100, code) for code, c, p in rows if p)
print("median chg: %.2f%%" % chg[len(chg)//2][0])
print("limit-up(>=9.8%%):", sum(1 for x, _ in chg if x >= 9.8), " limit-down(<=-9.8%%):", sum(1 for x, _ in chg if x <= -9.8))
con.close()
