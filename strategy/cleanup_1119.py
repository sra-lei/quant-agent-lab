import os, glob
p = os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/ermai_1119.log')
if os.path.exists(p):
    print("log size MB:", round(os.path.getsize(p)/1e6, 1))
    os.remove(p)
    print("removed log")
for f in glob.glob(os.path.expanduser('~/.hermes/profiles/quant/cache/scratch/*.log')):
    print("remaining:", f, round(os.path.getsize(f)/1e6, 1), "MB")
