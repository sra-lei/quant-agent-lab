import os, re, sys

LOG = "/home/ubuntu/.hermes/profiles/quant/cache/scratch/d1204/scan.log"
size = os.path.getsize(LOG)
for mb in (40, 120, 250, 400):
    win = min(size, mb * 1024 * 1024)
    with open(LOG, 'rb') as f:
        f.seek(size - win)
        tail = f.read().decode('utf-8', 'ignore')
    prog = re.findall(r'(\d+) 只已扫描, 池A: (\d+)', tail)
    if prog:
        print("log %.0f MB | window %dMB | progress: %s" % (size / 1e6, mb, prog[-1]))
        break
else:
    print("log %.0f MB | no progress in 400MB window" % (size / 1e6))
acc = re.findall(r'acc_one:(\S+)', tail)
print("last entity:", acc[-1] if acc else None)
for pat in ('池A', '池B', '池C', '池D', '池E'):
    hits = [l for l in tail.splitlines() if pat in l]
    if hits:
        print(" ", pat, "->", hits[-1].strip()[-140:])
