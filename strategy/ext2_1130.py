import os, re
p = '/home/ubuntu/.hermes/profiles/quant/cache/scratch/ermai_1130.log'
want = ('## 池A', '## 池C', '## 池D', '✅ 池')
last = {}
scan = []
with open(p, 'rb') as f:
    for raw in f:
        ln = raw.decode('utf-8', 'ignore').strip()
        if '只已扫描' in ln:
            m = re.search(r'(\d+)\s*只已扫描.*?池A:\s*(\d+)', ln)
            if m: scan.append((int(m.group(1)), int(m.group(2))))
        for w in want:
            if ln.startswith(w):
                last.setdefault(w, []).append(ln[:200])
print('scanned max:', scan[-1] if scan else None, '| n_progress_lines', len(scan))
for w in want:
    items = last.get(w, [])
    print(f'\n### {w}  ({len(items)})')
    for it in items:
        print('  ', it)
