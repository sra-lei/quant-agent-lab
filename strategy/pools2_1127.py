import os
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1127.log'
pats = ('✅', '淘汰=', '步', '池A:')
seen = []
with open(p, 'rb') as f:
    for raw in f:
        s = raw.decode('utf-8', 'ignore').strip()
        if not s: continue
        if ('淘汰=' in s) or s.startswith('✅') or ('只已扫描' in s and '池A' in s and '500' in s) or ('[步骤' in s) or ('池A（' in s and '共' in s):
            if s not in seen:
                seen.append(s)
for s in seen[:40]:
    print('|', s[:180])
