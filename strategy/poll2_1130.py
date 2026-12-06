import os, re
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1130.log'
sz = os.path.getsize(p)
print('log size MB: %.1f' % (sz/1e6))
for win in (120, 300):
    with open(p, 'rb') as f:
        f.seek(max(0, sz - win*1024*1024))
        data = f.read().decode('utf-8', 'ignore')
    prog = re.findall(r'→?\s*(\d+)\s*只已扫描', data)
    print(f'win{win}MB last progress:', prog[-1] if prog else 'none')
    if prog or win == 300:
        for kw in ['池A', '池B', '池C', '池D', '池E', '完成', 'Traceback', 'Error', 'acc_one']:
            hits = [ln for ln in data.splitlines() if kw in ln]
            if hits:
                print(f'  --{kw}-- ({len(hits)}): {hits[-1][:180]}')
        break
