import json, os, sys, sqlite3

DAY = sys.argv[1] if len(sys.argv) > 1 else '20261204'
ISO = "%s-%s-%s" % (DAY[:4], DAY[4:6], DAY[6:])
BASE = os.path.expanduser('~/zvt-home/data/em')
recon = json.load(open(os.path.expanduser('~/zvt-home/recon_%s.json' % DAY)))
out = []

keep = recon['keep']

def row(r):
    return "| %s %s | %.4f | %.2f | %+.2f%% | %s | %s | %.2f | %.2f |" % (
        r['code'], r['name'] or '', r.get('strength') or 0, r['buy_raw'], r['dist_pct'],
        r['struct'], r['trigger_date'], r['stop_rule'], r['stop_hard'] or 0)

out.append("## 候选（保留组，按力度降序，最多10只）")
out.append("")
if keep:
    out.append("| 代码 名称 | 力度 | 二买点 | 距入场价 | 结构 | 触发日期 | 收盘止损 | 硬止损 |")
    out.append("|---|---|---|---|---|---|---|---|")
    for r in keep[:10]:
        out.append(row(r))
    out.append("")
    out.append("> 止损口径：收盘跌破二买点即离场；硬止损取「前低/二买点较低者 × 0.98」，防盘中假破。")
else:
    out.append("无。")
out.append("")

for key, title in (('chase', '追高 >10%（红线，不报）'), ('broken', '当日破位（收盘 < 二买点，结构作废）'), ('bad', '数据异常')):
    lst = recon.get(key, [])
    if not lst:
        continue
    out.append("### %s：%d 只" % (title, len(lst)))
    out.append("")
    for r in lst[:12]:
        if key == 'bad':
            out.append("- %s %s — %s" % (r['code'], r.get('name') or '', r.get('reason')))
        else:
            out.append("- %s %s 力度%.4f 买点%.2f 收%.2f 距%+.2f%% %s 触发%s"
                       % (r['code'], r.get('name') or '', r.get('strength') or 0, r['buy_raw'],
                          r['close'], r['dist_pct'], r['struct'], r['trigger_date']))
    out.append("")

print("\n".join(out))
open(os.path.expanduser('~/zvt-home/report_body_%s.md' % DAY), 'w').write("\n".join(out))
