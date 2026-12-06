import sqlite3, statistics, os

BASE = os.path.expanduser("~/zvt-home/data/em")
TS = "2026-12-04 00:00:00"

def dist(db, tbl):
    con = sqlite3.connect(os.path.join(BASE, db))
    rows = con.execute(f"SELECT entity_id, close FROM {tbl} WHERE timestamp=?", (TS,)).fetchall()
    prev = dict(con.execute(f"SELECT entity_id, close FROM {tbl} WHERE timestamp='2026-12-03 00:00:00'"))
    chgs = []
    for eid, c in rows:
        p = prev.get(eid)
        if p and p > 0:
            chgs.append(c / p - 1)
    up = sum(1 for x in chgs if x > 0); dn = sum(1 for x in chgs if x < 0)
    print(f"{tbl}: rows={len(rows)} 涨={up} 跌={dn} 中位={statistics.median(chgs)*100:+.2f}% "
          f"极端(>|20%|)={sum(1 for x in chgs if abs(x)>0.20)}")
    con.close()
    return set(e for e, _ in rows)

dist("em_stock_1d_kdata.db", "stock_1d_kdata")
dist("em_stock_1d_hfq_kdata.db", "stock_1d_hfq_kdata")

# investigate the 45 without prev-day factor: compare hfq vs raw today
raw = sqlite3.connect(os.path.join(BASE, "em_stock_1d_kdata.db"))
hfq = sqlite3.connect(os.path.join(BASE, "em_stock_1d_hfq_kdata.db"))
r = dict(raw.execute("SELECT entity_id, close FROM stock_1d_kdata WHERE timestamp=?", (TS,)))
h = dict(hfq.execute("SELECT entity_id, close FROM stock_1d_hfq_kdata WHERE timestamp=?", (TS,)))
rprev = dict(raw.execute("SELECT entity_id, close FROM stock_1d_kdata WHERE timestamp='2026-12-03 00:00:00'"))
bad = []
for eid, hc in h.items():
    rc = r.get(eid)
    if rc and hc and abs(hc / rc - 1) > 0.001:
        ratio = hc / rc
        # ratio should equal hfq_prev/raw_prev
        hp = hfq.execute("SELECT close FROM stock_1d_hfq_kdata WHERE entity_id=? AND timestamp<'2026-12-04' ORDER BY timestamp DESC LIMIT 1", (eid,)).fetchone()
        rp_ = rprev.get(eid)
        expect = (hp[0] / rp_) if (hp and rp_) else None
        bad.append((eid, ratio, expect))
print("hfq/raw 比值异常只数:", len(bad))
# specifically: stocks with ratio==1.0 (factor defaulted) but with hfq history
susp = []
for eid in r:
    rp_ = rprev.get(eid)
    if rp_ is None:
        hp = hfq.execute("SELECT close FROM stock_1d_hfq_kdata WHERE entity_id=? AND timestamp<'2026-12-04' ORDER BY timestamp DESC LIMIT 1", (eid,)).fetchone()
        if hp and r.get(eid):
            susp.append((eid, r[eid], hp[0], h.get(eid), hp[0]/r[eid] if r[eid] else 0))
print("无前日 raw 但有 hfq 历史的:", len(susp))
for s in susp[:10]:
    print("  ", s)
raw.close(); hfq.close()
