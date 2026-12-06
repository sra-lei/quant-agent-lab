import re
p = "/home/ubuntu/.hermes/profiles/quant/cache/scratch/scan_1124.log"
with open(p, "rb") as f:
    f.seek(max(0, 1872506798 - 60*1024*1024))
    t = f.read().decode("utf-8", "ignore").replace("\r", "")
for pat in [r"→ (\d+) 只已扫描, 池A: (\d+)", r"## 池A（二买结构）淘汰=(\d+)", r"## 池B（3日涨幅过滤）淘汰=(\d+)",
            r"## 池C（均线\+趋势过滤）淘汰=(\d+)", r"## 池D（强势基因\+振幅过滤）淘汰=(\d+)", r"池E（最终候选-力度排序）共(\d+)只"]:
    m = re.findall(pat, t)
    print(pat, "->", m[-3:] if m else None)
