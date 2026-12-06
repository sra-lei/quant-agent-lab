import sqlite3, os

BASE = os.path.expanduser("~/zvt-home/data/em")
TS = "2026-12-04 00:00:00"
raw = sqlite3.connect(os.path.join(BASE, "em_stock_1d_kdata.db"), timeout=120)
hfq = sqlite3.connect(os.path.join(BASE, "em_stock_1d_hfq_kdata.db"), timeout=120)
hraw = sqlite3.connect(os.path.join(BASE, "em_stock_1d_hfq_kdata.db"), timeout=120)

prev_date = "2026-12-03"
prev_raw = dict(raw.execute("SELECT entity_id, close FROM stock_1d_kdata WHERE timestamp=?", (prev_date + " 00:00:00",)))
prev_hfq = dict(hfq.execute("SELECT entity_id, close FROM stock_1d_hfq_kdata WHERE timestamp=?", (prev_date + " 00:00:00",)))

missing = [e for e in dict(raw.execute("SELECT entity_id,1 FROM stock_1d_kdata WHERE timestamp=?", (TS,))) if e not in prev_raw]
print("需修 hfq 的股票数:", len(missing))

fixed, unfixable = 0, []
for eid in missing:
    row = hfq.execute("""SELECT open,close,high,low FROM stock_1d_hfq_kdata WHERE entity_id=? AND timestamp=?""",
                      (eid, TS)).fetchone()
    if not row:
        continue
    # latest common date with BOTH raw and hfq, before today
    cands = raw.execute("""SELECT timestamp, close FROM stock_1d_kdata
                           WHERE entity_id=? AND timestamp<? ORDER BY timestamp DESC LIMIT 20""", (eid, TS)).fetchall()
    f = None; base_ts = None
    for ts, rc in cands:
        hc = hfq.execute("SELECT close FROM stock_1d_hfq_kdata WHERE entity_id=? AND timestamp=?", (eid, ts)).fetchone()
        if hc and hc[0] and rc:
            f = hc[0] / rc; base_ts = ts[:10]; break
    if f is None:
        unfixable.append(eid); continue
    o, c, h, l = row
    hfq.execute("""UPDATE stock_1d_hfq_kdata SET open=?,close=?,high=?,low=? WHERE entity_id=? AND timestamp=?""",
                (o * f, c * f, h * f, l * f, eid, TS))
    fixed += 1

hfq.commit()
print("修正:", fixed, "| 无法修正:", len(unfixable), unfixable[:10])

# re-verify: today's hfq change vs its own prior close, flag extremes
bad = []
rows = hfq.execute("SELECT entity_id, close FROM stock_1d_hfq_kdata WHERE timestamp=?", (TS,)).fetchall()
for eid, c in rows:
    p = hfq.execute("SELECT close FROM stock_1d_hfq_kdata WHERE entity_id=? AND timestamp<? ORDER BY timestamp DESC LIMIT 1", (eid, TS)).fetchone()
    if p and p[0] and abs(c / p[0] - 1) > 0.21:
        bad.append((eid, p[0], c, round((c / p[0] - 1) * 100, 1)))
print("hfq 序列尾部涨跌超 21% 的只数:", len(bad))
for b in bad[:15]:
    print("  ", b)
raw.close(); hfq.close()
