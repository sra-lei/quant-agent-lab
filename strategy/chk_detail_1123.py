import sqlite3, os, json
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db); cur = con.cursor()
rec = json.load(open(os.path.expanduser('~/zvt-home/recon_20261123.json')))
for r in rec:
    code = r['code']
    rows = cur.execute("""select substr(timestamp,1,10), open, high, low, close, volume, turnover
                          from stock_1d_hfq_kdata where code=? and substr(timestamp,1,10)<='2026-11-23'
                          order by timestamp desc limit 25""", (code,)).fetchall()[::-1]
    print(f"\n=== {code} {r['name']} | 触发{r['trigger']} 二买点{r['buy_low']} close={r['close']} dist={r['dist']}% "
          f"struct={r['struct']} | MA5={r['ma5']} MA10={r['ma10']} MA20={r['ma20']} MA60={r['ma60']}")
    print("   日期         open   high   low    close   chg%   vol(万手)")
    prevc = None
    for d, o, h, l, c, v, t in rows[-8:]:
        chg = (c/prevc-1)*100 if prevc else 0
        print(f"   {d}  {o:6.2f} {h:6.2f} {l:6.2f} {c:6.2f}  {chg:+5.2f}%  {v/1e6:8.1f}")
        prevc = c
    # 20日区间
    w = cur.execute("""select max(high), min(low), sum(turnover)/1e8 from stock_1d_hfq_kdata
                       where code=? and substr(timestamp,1,10)<='2026-11-23' and substr(timestamp,1,10)>='2026-10-24'""",
                    (code,)).fetchone()
    print(f"   近20日: 高{w[0]:.2f} 低{w[1]:.2f} 成交额{w[2]:.1f}亿 | 距20日高 {(r['close']/w[0]-1)*100:+.1f}%")
con.close()
