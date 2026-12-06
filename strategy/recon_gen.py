"""通用结构复核：读 detail_YYYYMMDD.json，回库取当日 close 重算 距入场价/止损/是否破位。
用法: python3 recon_gen.py 20261123
"""
import sqlite3, os, json, sys

D8 = sys.argv[1] if len(sys.argv) > 1 else '20261123'
D = f"{D8[:4]}-{D8[4:6]}-{D8[6:8]}"
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db)
cur = con.cursor()

det_path = os.path.expanduser(f'~/zvt-home/detail_{D8}.json')
det = json.load(open(det_path))
out = []
for r in det:
    code = r['code']
    eid = ('stock_sh_%s' % code) if code.startswith('6') else ('stock_sz_%s' % code)
    rows = cur.execute("""select substr(timestamp,1,10), open, high, low, close, volume, turnover
                          from stock_1d_hfq_kdata where entity_id=? and substr(timestamp,1,10)<=?
                          order by timestamp desc limit 70""", (eid, D)).fetchall()
    rows = rows[::-1]
    if not rows or rows[-1][0] != D:
        print('MISSING today', code)
        out.append(dict(code=code, name=r.get('name'), status='异常-今日无数据',
                        strength=round(r['strength'], 4)))
        continue
    closes = [x[4] for x in rows]
    vols = [x[5] for x in rows]
    tclose, pclose = closes[-1], closes[-2]
    ma5, ma10, ma20 = sum(closes[-5:])/5, sum(closes[-10:])/10, sum(closes[-20:])/20
    ma60 = sum(closes[-60:])/60 if len(closes) >= 60 else None
    vol5 = sum(vols[-6:-1])/5
    buy_low = r['buy_low']
    dist = tclose/buy_low - 1
    st = r.get('struct') or ''
    struct = '类二买' if st == '类二买' else ('二买' if st.startswith('二买') else '一买底(跌破前低)')
    broken = tclose < buy_low
    status = '破位' if broken else ('追高>10%' if dist > 0.10 else '保留')
    out.append(dict(code=code, name=r.get('name'), strength=round(r['strength'], 4),
                    trigger=r.get('trigger_date'), buy_low=buy_low, close=tclose,
                    pct_today=round((tclose/pclose-1)*100, 2),
                    dist=round(dist*100, 2), stop=round(buy_low*0.98, 2),
                    struct=struct, broken=broken, status=status,
                    ma5=round(ma5, 2), ma10=round(ma10, 2), ma20=round(ma20, 2),
                    ma60=round(ma60, 2) if ma60 else None,
                    bull_ma=(ma5 > ma10 > ma20),
                    vol_ratio=round(vols[-1]/vol5, 2) if vol5 else None,
                    above_ma20=tclose > ma20))

out.sort(key=lambda x: -x['strength'])
keep = [x for x in out if x['status'] == '保留']
for tag in ('保留', '追高>10%', '破位', '异常-今日无数据'):
    print(f"\n=== {tag}: {sum(1 for x in out if x['status']==tag)} 只 ===")
    for x in out:
        if x['status'] == tag:
            print(f"{x['code']} {x.get('name','')} 力度{x['strength']:.4f} 现价{x['close']} "
                  f"距入场{x.get('dist','-')}% {x.get('struct','')} 触发{x.get('trigger','-')} "
                  f"止损{x.get('stop','-')} 今日{x.get('pct_today','-')}% 量比{x.get('vol_ratio','-')} "
                  f"MA多头{x.get('bull_ma','-')} 站MA20{x.get('above_ma20','-')}")
json.dump(out, open(os.path.expanduser(f'~/zvt-home/recon_{D8}.json'), 'w'), ensure_ascii=False, indent=1)
print(f"\nsaved recon_{D8}.json  total={len(out)} keep={len(keep)}")
con.close()
