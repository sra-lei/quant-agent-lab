import os
p = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/ermai_1126.log')
if os.path.exists(p):
    print('size MB %.0f' % (os.path.getsize(p)/1e6))
    os.remove(p)
    print('removed', p, os.path.exists(p))
print('scratch dir:', sorted(os.listdir(os.path.expanduser('~/.hermes/profiles/quant/cache/scratch')))[:10])
