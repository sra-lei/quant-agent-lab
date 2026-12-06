import re, os, sys
p = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/ermai_1126.log')
sz = os.path.getsize(p)
print('log size MB: %.1f' % (sz/1e6))
with open(p, 'rb') as f:
    f.seek(max(0, sz - 30_000_000))
    tail = f.read().decode('utf-8', 'ignore')
ms = re.findall(r'(\d+)\s?只已扫描, 池A: (\d+)', tail)
if ms:
    print('progress:', ms[-1])
else:
    acc = re.findall(r'acc_one: (bkz_\w+)', tail)
    print('no counter; last acc_one:', acc[-1] if acc else None)
for ln in tail.splitlines():
    if any(k in ln for k in ('池A', '池B', '池C', '池D', '池E', '结论', '完成', 'Error', 'Traceback')):
        s = ln.strip()
        if s and s.startswith(('✅', '❌', '【', '结论')) or '完成' in s or '池' in s and '✅' in s:
            print('|', s[:200])
