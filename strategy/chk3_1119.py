import sqlite3, os
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
for code in ['300983', '600408', '301178']:
    print('==', code)
    for r in con.execute("SELECT timestamp,open,close,low,high,volume FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 6", (code,)):
        print("  %s O%.2f C%.2f L%.2f H%.2f V%.0f" % (r[0][:10], r[1], r[2], r[3], r[4], r[5]))
