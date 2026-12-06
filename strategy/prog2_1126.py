import re, os
p = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/ermai_1126.log')
sz = os.path.getsize(p)
print('log size MB: %.1f' % (sz/1e6))
with open(p, 'rb') as f:
    f.seek(max(0, sz - 120_000_000))
    tail = f.read().decode('utf-8', 'ignore')
ms = re.findall(r'(\d+)\s?只已扫描, 池A: (\d+)', tail)
print('counter hits:', len(ms), 'last:', ms[-1] if ms else None)
acc = re.findall(r'acc_one: ([a-z0-9_]+)', tail)
print('last acc_one:', acc[-1] if acc else None)
pool = [l.strip() for l in tail.splitlines() if '池' in l and ('✅' in l or '❌' in l or 'Keep' in l)]
for l in pool[-12:]:
    print('|', l[:180])
