import os, sqlite3
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(META)
cols = [r[1] for r in con.execute("PRAGMA table_info(stock)").fetchall()]
print("cols:", cols)
for code in ['301178', '300983', '300746', '300314']:
    r = con.execute("SELECT * FROM stock WHERE code=?", (code,)).fetchone()
    print(code, r)
con.close()

SIG = os.path.expanduser('~/zvt-home/trade_signals.db')
c2 = sqlite3.connect(SIG)
print("signals 11-17:", c2.execute("SELECT count(*) FROM daily_signals WHERE trade_date='2026-11-17'").fetchone())
for row in c2.execute("""SELECT stock_code, name, strength, signal_type, main_tag, signal_source
                         FROM daily_signals WHERE trade_date='2026-11-17' ORDER BY strength DESC"""):
    print(row)
c2.close()
