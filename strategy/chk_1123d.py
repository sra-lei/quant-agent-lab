import sqlite3, os, glob

base = os.path.expanduser("~/zvt-home/data/em")
for f in sorted(glob.glob(base + "/*.db")):
    print(f, os.path.getsize(f)/1e6, "MB")

db = base + "/em_stock_1d_hfq_kdata.db"
if not os.path.exists(db):
    cands = [x for x in glob.glob(base + "/*.db") if "1d" in x or "kdata" in x]
    print("candidates:", cands)
    db = cands[0]

print("USING:", db)
con = sqlite3.connect(db)
cur = con.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tabs = [r[0] for r in cur.fetchall()]
print("tables:", tabs)
for t in tabs:
    try:
        cur.execute(f"SELECT count(*), min(timestamp), max(timestamp), count(distinct entity_id) FROM {t}")
        print(t, cur.fetchone())
    except Exception as e:
        print(t, "ERR", e)
con.close()
