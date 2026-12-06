import os, re, time
L = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1123.log'
st = os.stat(L)
print("now", time.strftime('%H:%M:%S'), "| log mtime", time.strftime('%H:%M:%S', time.localtime(st.st_mtime)),
      "| size MB", round(st.st_size/1e6,1))
with open(L, 'rb') as f:
    f.seek(max(0, st.st_size - 30_000_000))
    data = f.read().decode('utf-8', 'ignore')
scans = re.findall(r'(\d+) ?只已扫描, 池A: (\d+)', data)
print("last scan counters:", scans[-3:] if scans else None)
acc = re.findall(r'acc_one:(stock_[a-z]+_\d+)', data)
print("last acc:", acc[-1] if acc else None, "| n acc in last 30MB:", len(acc))
ts = re.findall(r'2026-11-23 (\d\d:\d\d:\d\d)', data)
print("last ts in log:", ts[-1] if ts else None)
pools = re.findall(r'✅ 池[A-E][^\n]*', data)
print("pool lines:", pools[-5:] if pools else None)
