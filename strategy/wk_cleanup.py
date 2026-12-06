import os
base = os.path.expanduser('~/zvt-home')
for f in ['wk_probe.py', 'wk_probe2.py', 'wk_bars.py', 'wk_iso.py', 'wk_attrib.py', 'wk_factor2.py', 'wk_out.txt']:
    p = os.path.join(base, f)
    try:
        os.remove(p); print('removed', f)
    except FileNotFoundError:
        print('skip', f)
print('\n保留：weekly_review.py（周度复盘主脚本）、wk_ic.py（close 对齐 IC）、weekly_2026W47.json、wk_factor_rows.csv')
print('报告：', os.path.expanduser('~/quant-reports/2026-W47-review.md'),
      os.path.getsize(os.path.expanduser('~/quant-reports/2026-W47-review.md')), 'bytes')
