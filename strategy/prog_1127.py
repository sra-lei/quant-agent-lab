import os, re, sys
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1127.log'
sz = os.path.getsize(p)
print('log MB:', round(sz/1e6,1))
with open(p, 'rb') as f:
    f.seek(max(0, sz-30_000_000))
    tail = f.read().decode('utf-8', 'ignore')
m = re.findall(r'(\d+) ?只已扫描, 池A: (\d+)', tail)
if m:
    print('progress:', m[-1])
else:
    acc = re.findall(r'acc_one: (\S+)', tail)
    if acc: print('last acc_one:', acc[-1])
pools = re.findall(r'.{0,40}(池[ABCDE]).{0,120}', tail)
if pools:
    seen = []
    for line in tail.splitlines():
        if '池A' in line or '池B' in line or '池C' in line or '池D' in line or '池E' in line or '结论' in line:
            l = line.strip()
            if l and l not in seen:
                seen.append(l)
    for l in seen[-12:]:
        print('|', l[:200])
print('end marker:', '完成' in tail[-200000:])
