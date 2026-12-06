import os, re, sys
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/erm_1125.log'
sz = os.path.getsize(p)
with open(p, 'rb') as f:
    f.seek(max(0, sz - 30_000_000))
    data = f.read().decode('utf-8', 'replace')
m = re.findall(r'(\d+) 只已扫描, 池A: (\d+)', data)
print('size %.1f MB' % (sz/1e6), '| progress:', m[-1] if m else 'none in tail')
acc = re.findall(r'acc_one:(\S+)', data)
print('last entity:', acc[-1] if acc else '?')
for line in data.splitlines():
    if '✅ 池' in line or '结论' in line or '完成!' in line:
        print(line.strip()[-200:])
