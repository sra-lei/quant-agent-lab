#!/home/ubuntu/.hermes/hermes-agent/venv/bin/python3
import sqlite3, os, sys, warnings, io, contextlib
warnings.filterwarnings('ignore')
sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")

EID = "stock_sz_300508"

# 1) Recent raw K-line (2026-06-15 onwards)
c = sqlite3.connect(os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db'))
print("===== RAW K-LINE (2026-06-15 onward) =====")
for r in c.execute(
    "SELECT timestamp, open, high, low, close FROM stock_1d_hfq_kdata "
    "WHERE entity_id=? AND timestamp>='2026-06-15' ORDER BY timestamp", (EID,)):
    ts = r[0][:10]
    print("%s  O:%7.2f H:%7.2f L:%7.2f C:%7.2f" % (ts, r[1], r[2], r[3], r[4]))
c.close()
