import os, glob
for p in ['/home/ubuntu/.hermes/profiles/quant/cache/scratch/daily_1120.log',
          '/home/ubuntu/.hermes/profiles/quant/cache/scratch/detail_1120.log']:
    if os.path.exists(p):
        sz = os.path.getsize(p) / 1e6
        os.remove(p)
        print('removed', p, round(sz, 0), 'MB')
import shutil
print('disk', shutil.disk_usage('/').free / 1e9, 'GB free')
