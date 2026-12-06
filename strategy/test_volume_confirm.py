"""验证量能确认：用今日 42 只已有信号，估算新过滤器的淘汰比例。"""
import sys, os, sqlite3
sys.path.insert(0, "/home/ubuntu/zvt-home")
import daily_er_mai as m

sig_db = os.path.expanduser("~/zvt-home/trade_signals.db")
zen_db = os.path.expanduser("~/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db")
meta_db = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")

s = sqlite3.connect("file:%s?mode=ro" % sig_db, uri=True)
z = sqlite3.connect("file:%s?mode=ro" % zen_db, uri=True)
mm = sqlite3.connect("file:%s?mode=ro" % meta_db, uri=True)
names = {c: n for c, n in mm.execute("SELECT code, name FROM stock")}

rows = s.execute("""SELECT stock_code, strength FROM daily_signals
                    WHERE trade_date='2026-12-02' AND signal_type='日线二买'
                    ORDER BY strength DESC""").fetchall()
print("今日信号:", len(rows))

pool = []
for code, st in rows:
    ex = "sh" if code.startswith("6") else "sz"
    eid = "stock_%s_%s" % (ex, code)
    r = z.execute("""SELECT substr(timestamp,1,10) FROM stock_1d_zen_factor
                     WHERE entity_id=? AND fenxing_power > 0
                     ORDER BY timestamp DESC LIMIT 1""", (eid,)).fetchone()
    if not r:
        continue
    pool.append({'entity_id': eid, 'strength': st, 'close': 0.0,
                 'signal_source': 'zvt', 'signal_date': r[0]})

print("可定位分型日:", len(pool))
kept, stats = m.step_volume_confirm(pool, verbose=False)
print("\n结果:", stats)
print("\n通过量能确认的（按力度）:")
for it in sorted(kept, key=lambda x: -x['strength'])[:20]:
    code = it['entity_id'].replace("stock_sh_", "").replace("stock_sz_", "")
    print("  %s %-6s 力度=%.4f 缩量=%.2f 放量=%.2f [%s]"
          % (code, names.get(code, "?"), it['strength'],
             it.get('vol_shrink', 0) or 0, it.get('vol_expand', 0) or 0,
             it.get('vol_state')))
