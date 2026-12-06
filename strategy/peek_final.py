import json, os
p = os.path.expanduser('~/zvt-home/final_20261203.json')
d = json.load(open(p))
print(type(d), len(d))
if isinstance(d, dict):
    print(list(d.keys())[:10])
    for k in list(d.keys())[:2]:
        print(k, json.dumps(d[k], ensure_ascii=False)[:400])
else:
    print(json.dumps(d[0], ensure_ascii=False, indent=1)[:1200])
    print('---keys---', list(d[0].keys()))
