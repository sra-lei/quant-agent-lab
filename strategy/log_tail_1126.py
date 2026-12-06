import os
p = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/ermai_1126.log')
sz = os.path.getsize(p)
with open(p, 'rb') as f:
    f.seek(max(0, sz - 400_000))
    tail = f.read().decode('utf-8', 'ignore')
keys = ('##', '池A', '池B', '池C', '池D', '池E', '结论', '完成', '候选')
lines = [l.rstrip() for l in tail.splitlines() if any(k in l for k in keys)]
for l in lines[-60:]:
    print(l[:240])
