import os, glob
paths = []
paths += glob.glob(os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/ermai_20261117.log'))
paths += glob.glob(os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/sync_1117*.log'))
for p in paths:
    try:
        sz = os.path.getsize(p)
        os.remove(p)
        print("removed", p, sz)
    except Exception as e:
        print("fail", p, e)
print("reports:", sorted(os.listdir(os.path.expanduser('~/quant-reports')))[-3:])
