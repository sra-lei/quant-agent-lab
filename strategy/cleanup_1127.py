import os, shutil
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1127.log'
if os.path.exists(p):
    sz = os.path.getsize(p)
    os.remove(p)
    print('removed', round(sz/1e9,2), 'GB')
tot, used, free = shutil.disk_usage('/home')
print('disk used %:', round(used/tot*100,1), 'free GB:', round(free/1e9,1))
print('report exists:', os.path.exists('/home/ubuntu/quant-reports/2026-11-27-signals.md'))
