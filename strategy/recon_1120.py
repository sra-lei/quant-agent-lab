import sqlite3, os, json
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()
D = '2026-11-20'
det = json.load(open(os.path.expanduser('~/zvt-home/detail_20261120.json')))
out = []
for r in det:
    code = r['code']
    eid = ('stock_sh_%s' % code) if code.startswith('6') else ('stock_sz_%s' % code)
    rows = cur.execute("""select substr(timestamp,1,10), open, high, low, close, volume, turnover
                          from stock_1d_hfq_kdata where entity_id=? and substr(timestamp,1,10)<=?
                          order by timestamp desc limit 70""", (eid, D)).fetchall()
    rows = rows[::-1]
    if not rows or rows[-1][0] != D:
        print('MISSING today', code); continue
    dates = [x[0] for x in rows]
    closes = [x[4] for x in rows]
    vols = [x[5] for x in rows]
    tclose = closes[-1]; pclose = closes[-2]
    ma5 = sum(closes[-5:]) / 5
    ma10 = sum(closes[-10:]) / 10
    ma20 = sum(closes[-20:]) / 20
    vol5 = sum(vols[-6:-1]) / 5
    buy_low = r['buy_low']
    dist = tclose / buy_low - 1
    st = r.get('struct')
    struct = '类二买' if st == '类二买' else ('二买' if st.startswith('二买') else '一买底(跌破前低)')
    broken = tclose < buy_low
    status = '破位' if broken else ('追高' if dist > 0.10 else '保留')
    out.append(dict(code=code, name=r['name'], strength=round(r['strength'], 4), tag=r.get('tag'),
                    trigger=r['trigger_date'], buy_low=buy_low, close=tclose,
                    pct_today=round((tclose/pclose-1)*100, 2),
                    dist=round(dist*100, 2), stop=round(buy_low*0.98, 2),
                    struct=struct, broken=broken, status=status,
                    ma5=round(ma5, 2), ma10=round(ma10, 2), ma20=round(ma20, 2),
                    vol_ratio=round(vols[-1]/vol5, 2) if vol5 else None,
                    above_ma20=tclose > ma20))
out.sort(key=lambda x: -x['strength'])
print(json.dumps(out, ensure_ascii=False, indent=1))
json.dump(out, open(os.path.expanduser('~/zvt-home/recon_20261120.json'), 'w'), ensure_ascii=False, indent=1)
con.close()
