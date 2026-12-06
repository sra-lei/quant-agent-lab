import json, os

DAY = '20261204'
DATE = '2026-12-04'
info = json.load(open(os.path.expanduser('~/zvt-home/final_%s.json' % DAY)))
recon = json.load(open(os.path.expanduser('~/zvt-home/recon_%s.json' % DAY)))

keep = sorted(recon['keep'], key=lambda x: -(x.get('strength') or 0))
chase = sorted(recon['chase'], key=lambda x: -(x.get('strength') or 0))
broken = sorted(recon['broken'], key=lambda x: -(x.get('strength') or 0))

L = []
L.append("# 日线二买信号 · %s" % DATE)
L.append("")
L.append("## 数据基线")
L.append("")
L.append("| 项 | 值 |")
L.append("|---|---|")
L.append("| 最新交易日 | 2026-12-04（周五） |")
L.append("| 覆盖股票数 | 4428 只（raw 表 / hfq 表当日各 4428 条，双表一致） |")
L.append("| 本次新增K线 | 4428 条 × 2 表（`backfill_both.py`，新浪快照口径；45 只前日缺失股票按最近共同交易日比价补算 hfq） |")
L.append("| 当日宽度 | 涨 382 / 跌 3984 / 平 17，中位 **-4.19%**，跌停级(≤-9.8%) 107 只 |")
L.append("| 成交额 | 16671 亿（前日 13523 亿，环比 +23.3%） |")
L.append("| 站上 MA20 | 23.4%（4381 只有效样本） |")
L.append("| 指数 | 上证 3618.69 (-1.24%) / 深成 10701.06 (-3.03%) / 创业板 2354.09 (-4.48%) |")
L.append("| 价格校验 | 抽样对腾讯行情复核 4/4 一致（301261 77.48 / 603112 15.85 / 002708 27.06 / 300717 17.92） |")
L.append("")
L.append("> 数据管道说明：交易日 15:10 的 `incremental_sync.py` step1+step2 按既定口径跳过（T 日收盘后端点仍只到 T-1、纯耗 9 分钟），当日 K 线由 `backfill_both.py 20261204` 补齐，17 秒写入 4428 条，raw/hfq 两表涨跌分布完全一致。")
L.append("")
L.append("## 候选（按力度排序，取前 10 只）")
L.append("")
L.append("| # | 代码 名称 | 力度 | 结构 | 二买点 | 现价 | 距入场价 | 今日 | 触发日期 | 收盘止损 | 硬止损(前低×0.98) | 板块 |")
L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
for i, r in enumerate(keep[:10], 1):
    x = info[r['code']]
    hard = r['stop_hard'] or 0
    flag = " *" if r['buy_raw'] and hard < r['buy_raw'] * 0.92 else ""
    L.append("| %d | %s %s | %.4f | %s | %.2f | %.2f | %+.2f%% | %+.2f%% | %s | %.2f | %.2f%s | %s |"
             % (i, r['code'], r['name'], r['strength'], r['struct'], r['buy_raw'], r['close'],
                r['dist_pct'], x['chg_today'] or 0, r['trigger_date'], r['stop_rule'], hard, flag,
                x['industry']))
L.append("")
L.append("> `*` = 前低距二买点超过 8%，硬止损偏离过远，仅作极端风控参考，实操以「收盘跌破二买点」离场。")
L.append("")
rest = keep[10:]
if rest:
    L.append("其余 %d 只（力度降序）：%s" % (len(rest), "；".join(
        "%s %s %.4f 距%+.2f%%" % (r['code'], r['name'], r['strength'], r['dist_pct']) for r in rest)))
    L.append("")
L.append("### 剔除组（红线 / 破位）")
L.append("")
L.append("| 代码 名称 | 力度 | 二买点 | 现价 | 距入场价 | 今日 | 原因 |")
L.append("|---|---|---|---|---|---|---|")
for r in chase:
    x = info[r['code']]
    L.append("| %s %s | %.4f | %.2f | %.2f | %+.2f%% | %+.2f%% | 追高 >10%%，不报 |"
             % (r['code'], r['name'], r['strength'], r['buy_raw'], r['close'], r['dist_pct'], x['chg_today'] or 0))
for r in broken:
    x = info[r['code']]
    L.append("| %s %s | %.4f | %.2f | %.2f | %+.2f%% | %+.2f%% | 收盘 < 二买点，结构作废 |"
             % (r['code'], r['name'], r['strength'], r['buy_raw'], r['close'], r['dist_pct'], x['chg_today'] or 0))
L.append("")
L.append("## 淘汰统计")
L.append("")
L.append("| 阶段 | 剩余 | 淘汰 | 说明 |")
L.append("|---|---|---|---|")
L.append("| 全市场扫描 | 4387 只 | — | 池A=底分型初选（S1 即时源） |")
L.append("| 池A → 池B | 304 → 304 | 0 | 3 日涨幅 ≥10% 过滤：急跌日无人触发，零淘汰 |")
L.append("| 池B → 池C | 304 → 83 | 221 | 均线+趋势（MA5>MA10、站上 MA20）：淘汰率 72.7%，急跌日体现最重 |")
L.append("| 池C → 池D | 83 → 27 | 56 | 强势基因 + 振幅过滤 |")
L.append("| 池D → 池E | 27 → 27 | 0 | 力度排序，全部进入候选 |")
L.append("| 复核（保留/追高/破位） | 27 → 21 | 2 追高 + 4 破位 | 破位 = 今日收盘跌破二买点，结构作废 |")
L.append("")
L.append("## 结论")
L.append("")
L.append("**首推：002708 光洋股份** — 力度 0.0780 居前，二买点 26.40、现价 27.06（距入场 +2.50%），今日逆势 +2.50% 且成交 30.7 亿为池内最活跃；汽车零部件同板块另有 301529 福赛科技、301550 斯菱智驱入选，构成板块共振。")
L.append("")
L.append("**但今日不宜满仓/追单**：全市场中位 -4.19%、107 只跌停级、仅银行板块收红，21 只候选全部是「跌出来的底分型」，触发日集中在 11-27～12-03。放量急跌日的底分型有效性明显低于缩量回踩，须次日缩量不破位再确认。")
L.append("")
L.append("操作口径：")
L.append("")
L.append("- 仓位：单票 ≤5%，首次试仓 ≤2 成总仓，只做 1–2 只（首推 002708；次选 301529 福赛科技，力度 0.0816、距入场 +2.58%、今日 +1.22%）")
L.append("- 止损：**收盘跌破二买点即离场**（002708 为 26.40）；硬止损 21.95（前低×0.98），仅防极端")
L.append("- 不参与：皇台酒业（+30.81%）、古井贡酒（+13.39%）已远离入场点；301119 / 603236 / 301085 / 603336 今日收盘已破二买点")
L.append("- 若明日大盘继续放量下杀，全部候选作废，等新底分型")

md = "\n".join(L) + "\n"
out = os.path.expanduser('~/quant-reports/%s-signals.md' % DATE)
os.makedirs(os.path.dirname(out), exist_ok=True)
open(out, 'w').write(md)
print(out, len(md), "chars")
print(md[:1200])
