import os, sqlite3
meta_db = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
conn = sqlite3.connect(meta_db)
rows = conn.execute("""
    SELECT code, name, entity_id FROM stock
    WHERE exchange IN ('sh','sz')
    AND (code >= '600000' OR code >= '000000' AND code < '003000'
         OR code >= '300000' AND code < '302000')
""").fetchall()
print('scan universe =', len(rows))
import collections
pref = collections.Counter(c[:3] for c, _, _ in rows)
print('by prefix:', dict(sorted(pref.items())))
st = [c for c, n, _ in rows if 'ST' in (n or '')]
print('ST count:', len(st))
conn.close()

p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1130.log'
print('log MB before delete: %.0f' % (os.path.getsize(p)/1e6))
os.remove(p)
print('log removed:', not os.path.exists(p))
