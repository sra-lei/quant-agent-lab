import sqlite3, os
con = sqlite3.connect(os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db'))
cur = con.cursor()
for code, nm in [('002226','江南化工'),('603170','宝立食品'),('000729','燕京啤酒'),('600258','首旅酒店')]:
    rs = cur.execute("""select substr(timestamp,1,10), open, high, low, close, round(volume/1e4,1)
                        from stock_1d_hfq_kdata where code=? order by timestamp desc limit 12""", (code,)).fetchall()
    print(f"=== {code} {nm} (近12日: 日期 开 高 低 收 量万手) ===")
    for r in reversed(rs):
        print("  ", r)
con.close()
