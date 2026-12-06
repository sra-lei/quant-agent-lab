import os, re
p = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/scan_1202.log')
s = os.path.getsize(p)
f = open(p, 'rb'); f.seek(max(0, s - 200*1024*1024)); d = f.read().decode('utf-8', 'ignore'); f.close()
nums = re.findall(r'(\d+) 只已扫描', d)
print('max scanned marker:', max(int(x) for x in nums) if nums else None, '| count markers', len(nums))
poolA = re.findall(r'✅ 池A: (\d+) 只', d)
print('poolA line:', poolA[-1] if poolA else None)
# universe line near start of scan
f2 = open(p, 'rb'); d2 = f2.read(4*1024*1024).decode('utf-8', 'ignore'); f2.close()
for l in d2.splitlines():
    if re.search(r'(扫描|股票列表|共\s*\d+\s*只|universe|过滤后)', l) and 'INFO' not in l:
        print('HEAD:', l.strip()[:180])
