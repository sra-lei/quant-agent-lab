import sqlite3, os, json
RAW = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_kdata.db')
D, P = '2026-12-03', '2026-12-02'
con = sqlite3.connect(f'file:{RAW}?mode=ro', uri=True); cur = con.cursor()
track = [('301119', '正强股份', 24.41), ('301337', '亚华电子', 22.42), ('300380', '安硕信息', 23.94), ('300377', '赢时胜', 13.16)]
print("== 12-02 候选跟踪（raw 真实价口径）==")
out = []
for code, name, buy in track:
    row = cur.execute("SELECT open,high,low,close FROM stock_1d_kdata WHERE code=? AND timestamp=?", (code, D+' 00:00:00')).fetchone()
    pv = cur.execute("SELECT close FROM stock_1d_kdata WHERE code=? AND timestamp=?", (code, P+' 00:00:00')).fetchone()
    if not row: print(code, name, '无当日数据'); continue
    o, h, l, c = row
    chg = (c/pv[0]-1)*100 if pv else 0
    dist = (c/buy-1)*100
    if c < buy: st = '破位'
    elif l > buy: st = '未成交(未回踩到买点)'
    elif dist > 10: st = '成交但已追高>10%'
    else: st = '成交'
    print(f"{code} {name}: 买点{buy:.2f} 开{o:.2f} 高{h:.2f} 低{l:.2f} 收{c:.2f} 当日{chg:+.2f}% 距买点{dist:+.2f}% → {st}")
    out.append({'code': code, 'name': name, 'buy': buy, 'open': round(o,2), 'high': round(h,2), 'low': round(l,2),
                'close': round(c,2), 'chg': round(chg,2), 'dist': round(dist,2), 'status': st,
                'trigger': '2026-12-01'})
json.dump(out, open(os.path.expanduser('~/zvt-home/track_20261203.json'), 'w'), ensure_ascii=False)
con.close()
