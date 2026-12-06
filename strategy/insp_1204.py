import json, os
recon = json.load(open(os.path.expanduser('~/zvt-home/recon_20261204.json')))
info = json.load(open(os.path.expanduser('~/zvt-home/final_20261204.json')))
r = recon['keep'][0]
for k, v in r.items():
    print(k, type(v).__name__, repr(v)[:60])
print("---info---")
x = list(info.values())[0]
for k in ('chg_today', 'industry', 'group'):
    print(k, type(x.get(k)).__name__, x.get(k))
