import os, re
p = "/home/ubuntu/.hermes/profiles/quant/cache/scratch/scan_1124.log"
sz = os.path.getsize(p)
with open(p, "rb") as f:
    f.seek(max(0, sz - 30*1024*1024))
    tail = f.read().decode("utf-8", "ignore")
m = re.findall(r"(\d+) ?只已扫描, 池A: (\d+)", tail)
print("size_MB=%.0f" % (sz/1e6), "last_progress:", m[-1] if m else None)
acc = re.findall(r"acc_one: (\d{6})", tail)
print("last acc_one:", acc[-1] if acc else None)
for pool in "ABCDE":
    n = len(re.findall("池%s" % pool, tail))
    if n:
        print("池%s mentions:" % pool, n)
