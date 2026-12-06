import sqlite3, os, json
DBR = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_kdata.db')
r = sqlite3.connect(f'file:{DBR}?mode=ro', uri=True); rc = r.cursor()
track = json.load(open(os.path.expanduser('~/zvt-home/track_1204.json')))
dates = [x[0][:10] for x in rc.execute("SELECT DISTINCT timestamp FROM stock_1d_kdata WHERE timestamp>='2026-11-20' ORDER BY timestamp")]
d5 = dates[-6]; d20 = dates[-21] if len(dates) >= 21 else dates[0]
print('基准 5日=', d5, '20日=', d20)
print("%-6s %-6s %8s %8s %8s" % ('代码','名称','5日%','20日%','距买入'))
for o in track:
    c = o['close']
    b5 = rc.execute("SELECT close FROM stock_1d_kdata WHERE code=? AND timestamp=?", (o['code'], d5+' 00:00:00')).fetchone()
    b20 = rc.execute("SELECT close FROM stock_1d_kdata WHERE code=? AND timestamp=?", (o['code'], d20+' 00:00:00')).fetchone()
    r5 = (c/b5[0]-1)*100 if b5 and b5[0] else None
    r20 = (c/b20[0]-1)*100 if b20 and b20[0] else None
    print("%-6s %-6s %8s %8s %+8.2f" % (o['code'], o['name'],
        ('%+.2f' % r5) if r5 is not None else '-', ('%+.2f' % r20) if r20 is not None else '-', o['dist']))
r.close()
