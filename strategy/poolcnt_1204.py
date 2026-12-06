import os, re
LOG = "/home/ubuntu/.hermes/profiles/quant/cache/scratch/d1204/scan.log"
size = os.path.getsize(LOG)
# read last 300MB in chunks, keep only matching lines
win = min(size, 300 * 1024 * 1024)
with open(LOG, 'rb') as f:
    f.seek(size - win)
    data = f.read().decode('utf-8', 'ignore')
hits = [l.strip() for l in data.splitlines() if '淘汰' in l and '池' in l]
print("淘汰行数:", len(hits))
for l in hits[-30:]:
    print(l[:180])
print("\n--- counts by pool ---")
from collections import Counter
c = Counter()
for l in data.splitlines():
    m = re.match(r'## 池([A-E])', l.strip())
    if m:
        c[m.group(1)] += 1
print(dict(c))
