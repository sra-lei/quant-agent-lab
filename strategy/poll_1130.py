import os, re, sys
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1130.log'
sz = os.path.getsize(p)
print('log size MB: %.1f' % (sz/1e6))
with open(p, 'rb') as f:
    f.seek(max(0, sz - 30*1024*1024))
    data = f.read().decode('utf-8', 'ignore')
prog = re.findall(r'→?\s*(\d+)\s*只已扫描[^\n]*', data)
print('last progress lines:', prog[-3:] if prog else 'none')
for kw in ['池A', '池B', '池C', '池D', '池E', '完成', '结论', 'Traceback', 'Error']:
    hits = [ln for ln in data.splitlines() if kw in ln]
    if hits:
        print(f'--{kw}-- ({len(hits)})')
        for h in hits[-3:]:
            print('   ', h[:200])
