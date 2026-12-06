import sqlite3
db = "/home/ubuntu/zvt-home/data/em/em_stock_1d_hfq_kdata.db"
con = sqlite3.connect(db)
c = con.cursor()
c.execute("""SELECT count(*), sum(high<low), sum(close>high+1e-6), sum(close<low-1e-6),
 sum(open>high+1e-6), sum(open<low-1e-6), sum(close<=0)
 FROM stock_1d_hfq_kdata WHERE timestamp='2026-11-24 00:00:00'""")
print("rows,bad_hl,bad_ch,bad_cl,bad_oh,bad_ol,nonpos:", c.fetchone())
# 涨跌幅分布
c.execute("""SELECT count(*) FROM stock_1d_hfq_kdata a
 JOIN stock_1d_hfq_kdata b ON a.entity_id=b.entity_id AND b.timestamp='2026-11-23 00:00:00'
 WHERE a.timestamp='2026-11-24 00:00:00' AND a.close/b.close-1 > 0.11""")
print("chg>11% 家数:", c.fetchone()[0])
c.execute("""SELECT count(*), round(avg(a.close/b.close-1)*100,2) FROM stock_1d_hfq_kdata a
 JOIN stock_1d_hfq_kdata b ON a.entity_id=b.entity_id AND b.timestamp='2026-11-23 00:00:00'
 WHERE a.timestamp='2026-11-24 00:00:00'""")
print("覆盖家数, 平均涨幅%:", c.fetchone())
# 成交额合计（元 → 亿）
c.execute("SELECT round(sum(turnover)/1e8,1) FROM stock_1d_hfq_kdata WHERE timestamp='2026-11-24 00:00:00'")
print("成交额合计(亿):", c.fetchone()[0])
con.close()
