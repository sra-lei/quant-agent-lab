import os, re, json
p = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/scan_1202.log')
size = os.path.getsize(p)
f = open(p,'rb'); f.seek(max(0,size-5*1024*1024)); d = f.read().decode('utf-8','ignore'); f.close()
lines = [l.strip() for l in d.splitlines()]
# total scanned hints
for l in lines:
    if '共' in l and ('只' in l) and ('扫描' in l or '池E' in l):
        print('L:', l[:200])
print('--- last 25 interesting ---')
keep = [l for l in lines if re.search(r'池[A-E]|完成|扫描|Top|✅', l)]
for l in keep[-15:]:
    print(l[:180])

det = json.load(open(os.path.expanduser('~/zvt-home/detail_20261202.json')))
print('\n--- detail keys ---', list(det[0].keys()))
for r in det:
    if r['code'] in ('301119','301337','300380','300377'):
        print({k: (round(v,4) if isinstance(v,float) else v) for k,v in r.items()})
