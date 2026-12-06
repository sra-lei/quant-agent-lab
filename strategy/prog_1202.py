import os, re, sys
p = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/scan_1202.log')
size = os.path.getsize(p)
for win in (30, 120, 300):
    f = open(p, 'rb')
    f.seek(max(0, size - win * 1024 * 1024))
    data = f.read().decode('utf-8', 'ignore')
    f.close()
    ms = re.findall(r'(\d+) ?只已扫描, 池A: (\d+)', data)
    if ms:
        print('log %.1f MB | window %dMB | last progress: %s' % (size/1e6, win, ms[-1]))
        break
else:
    print('log %.1f MB | no progress marker in last 300MB' % (size/1e6))
# tail lines of interest
lines = data.splitlines()
keep = [l for l in lines if ('池A' in l or '池B' in l or '池C' in l or '池D' in l or '池E' in l or '完成' in l or 'Top' in l)]
for l in keep[-12:]:
    print('  ', l[:200])
