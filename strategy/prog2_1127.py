import os, re
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1127.log'
sz = os.path.getsize(p)
with open(p, 'rb') as f:
    f.seek(max(0, sz-8_000_000))
    tail = f.read().decode('utf-8', 'ignore')
lines = tail.splitlines()
print('log MB:', round(sz/1e6,1), 'tail lines:', len(lines))
hits = [l for l in lines if ('只已扫描' in l or '池A' in l or '池B' in l or '池C' in l or '池D' in l or '池E' in l or 'acc_one' in l)]
for l in hits[-10:]:
    print('|', l.strip()[:180])
print('--- last 6 lines ---')
for l in lines[-6:]:
    print('>', l.strip()[:180])
