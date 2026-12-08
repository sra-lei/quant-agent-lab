# 复刻 TauricResearch/TradingAgents（2026-12-07）

## 决策

以用户指定的仓库 [TauricResearch/TradingAgents](https://github.com/TauricResearch/TradingAgents) 为唯一来源，把它的**智能体提示词、工作流、可移植的计算工具**复刻进 quant-agent-lab，用于固定的个股深度分析流程。

复刻的智能体名称统一加前缀 **`【复刻】TA·`**，并写入 `agent_configs.origin = "TauricResearch/TradingAgents"`，前端「智能体」列表用紫色 **复刻** 标签区分。

## 复刻了 5 个智能体

| 名称 | 对应上游 | 工具 |
|---|---|---|
| `custom_ta_equity` 【复刻】TA·基本面研究 | `specs/agents/equity.md` | market.quotes / market.fundamentals / market.announcements / calc.risk |
| `custom_ta_quant` 【复刻】TA·量化研究 | `specs/agents/quant.md` | zvt.kline / calc.indicators / calc.risk / calc.beta / market.breadth |
| `custom_ta_macro` 【复刻】TA·宏观策略 | `specs/agents/macro.md` | fuyao.index_quotes / market.breadth / zvt.breadth / fuyao.limit_stats / fuyao.hot_stocks |
| `custom_ta_risk` 【复刻】TA·风险分析 | `specs/agents/risk.md` | calc.risk / calc.beta / zvt.kline / market.fundamentals / market.announcements |
| `custom_ta_full` 【复刻】TA·个股深度分析 | `specs/skills/full-analysis/SKILL.md` | 上述 12 个工具合并 |

生成脚本：`strategy/seed_replica_agents.py`（可重复执行，按 agent_id upsert）。

## 提示词保留了哪些纪律

上游提示词里最值钱的不是分析框架，而是这四条约束，原样保留并写进每个智能体的 `role`：

1. 每个数字要能说出**来源、口径、日期**，拿不到就说「数据缺失」，不得估算
2. 区分**数据 / 计算值 / 推断**，计算值要标明是计算
3. 窗口类指标必须带窗口（「近 250 个交易日」），不能写成无条件结论
4. 只输出研究结论与证据，**不输出买卖指令、目标价、仓位比例、止损止盈**

## 工具映射

上游 26 个工具里，只有 6 类能在 A 股本地数据上落地；其余如实标注为不可用，不假装存在。

| 上游工具 | 我们的对应 | 状态 |
|---|---|---|
| `quote` | `market.quotes` | ✅ |
| `price_history` | `zvt.kline` | ✅ |
| `technicals` / `indicators` | `calc.indicators` | ✅ 部分（MA/量比/区间涨跌） |
| `returns_risk` / `beta` | **`calc.risk` / `calc.beta`（本次移植）** | ✅ 新增 |
| `markets` / `screen` | `market.breadth` / `fuyao.index_quotes` / `zvt.breadth` | ✅ 部分 |
| `statements` / `profile` / `estimates` | `market.fundamentals` | ⚠️ 字段不全（财务数据为空） |
| `filings` / `filing_section` / `news` / `article` | `market.announcements` | ⚠️ 公告源不稳定 |
| `ownership` / `corporate_actions` / `comps` / `dcf` / `macro_series` / `prediction_markets` / `tauric_view` | — | ❌ 无数据源 |

### 新移植的两个计算工具

对应 `src/tools/risk.ts` 与 `src/tools/correlation.ts`，用本地后复权日线实现：

- **`calc.risk`**：5/20/60/120/250 日收益、年化收益与波动、最大回撤及是否修复、Sharpe / Sortino / Calmar、VaR95 / ES95、最好最差单日
- **`calc.beta`**：相对基准的 beta、年化 alpha、相关系数、波动率比、共同交易日样本数

两者都只做**可复现计算**，窗口不足时返回 `null` 并说明，不做外推。

## 工作流的现实差异

上游是**并行子智能体**：4 个 specialist 同时开工，主笔汇总。我们的运行时目前是**单智能体串行**，所以：

- `custom_ta_full` 把四个视角写进 7 步工作流，由同一个智能体依次执行（工具调用是真实的）
- 4 个 specialist 也可以**单独跑**，得到更细的分项结论

要真正并行委派，需要在运行时增加「智能体调用智能体」的能力，列为下一步。

## 已验证

**量化研究**（`custom_ta_quant`，600519）：

```
耗时 20.7s ｜ tokens 8,348 ｜ 工具调用 5 个全部命中 ｜ format_ok
```

输出里主动发现了两个工具的价格口径冲突：

> zvt.kline 是后复权价（约 13,000），calc.indicators 的 last_close 是 1,532.88，属另一价格空间，不可跨工具拼比点位

这正是复刻过来的纪律在起作用：**宁可报告口径冲突，也不把两个数强行凑成一个结论**。

**个股深度分析**（`custom_ta_full`，600519）：

```
tokens 15,596 ｜ 工具调用 11 个 ｜ 输出 5,532 字 ｜ format_ok
```

三个值得记录的行为：

1. **主动发现并量化口径冲突**：`market.quotes` 收盘 1532.88 与 `zvt.kline` 后复权 13,190~13,490 不一致，它用两日收益率（+1.885%）反推出比例常数约 8.8825，然后声明「报告价格一律用现价、趋势一律用百分比」，没有硬拼两个数。
2. **缺失数据全部标注**：净利同比、历史 PE 分位、同业可比、股息率均写「数据缺失」，并说明结论因此不可复核。
3. **评级带期限、不带价位**：观点为「持有（12 个月）」，同时写明"不给出价位、仓位、买卖与止损指令"；正文中出现的"增持/减持"是在解释"为什么不是增持/减持"，不是建议。

## 追加：从 skills 复用过来的三件套（同日）

上游 `specs/skills/` 的 16 个 skill 里，能落到我们数据上的有三条已做成智能体：

| 智能体 | 对应 skill | 说明 |
|---|---|---|
| `custom_ta_technical` 【复刻】TA·技术面分析 | `technical-analysis` | 依赖本次扩展的 `calc.indicators` |
| `custom_ta_thesis` 【复刻】TA·论点证伪 | `thesis-review` | 纯方法：魔鬼代言人 + 事前验尸 + 共识差异 + 失效条件 |
| `custom_ta_scenario` 【复刻】TA·情景推演 | `scenario-analysis` | 纯方法：三档驱动因素 + 含义 + 观察信号 |

其余 skill 的取舍：`market-brief` / `performance-comparison` / `company-snapshot` 可改写成 A 股版；`dcf-valuation`、`earnings-preview`、`earnings-review`、`filing-review`、`macro-outlook`、`sector-review` 因缺美股/财报/板块数据源，不采用。

### calc.indicators 扩展

原来只有 MA5/10/20、量比、区间涨跌。现补齐（对应上游 `technicals`）：

- RSI14（Wilder 平滑）、MACD(12,26,9) 含 DIF/DEA/柱、
- BOLL20 上下轨、ATR14、ADX14、Stoch(9,3)、MA50 / MA200、
- 近 30 根内的均线穿越事件（带日期）、收盘相对 MA20 的偏离度
- 明确返回 `price_basis`（hfq/raw），并把「数据不足 → null，不外推」写进 note

优先走本地后复权日线，与 `calc.risk` / `calc.beta` 同源，顺带缓解了此前「indicators 和 kline 价格口径不一致」的问题。

### 实测

| 智能体 | 耗时 | tokens | 工具 | 结果 |
|---|---|---|---|---|
| 技术面分析 | 19.2s | 7,744 | 3 | ADX 43.67、RSI 70.55、Stoch K=100、站上 BOLL 上轨 0.62%，结论是「过热读数」而不是「买入信号」 |
| 论点证伪 | 33.7s | 9,647 | 5 | 主动发现基准数据缺陷，拒绝用坏数据算相对收益 |

**论点证伪这一跑，顺带暴露了一个真实数据问题**：

> `calc.beta(600519 vs 000300)` 报「本地库没有 000300 的日线数据」，而 `market.quotes(000300)` 却返回一条**自相矛盾**的序列：收盘 409.6、单日 430.18 → 516.15（+20%）、成交量 null。

智能体没有拿这条坏序列凑结论，而是判定「相对收益不可裁定」。这说明纪律在起作用，但**基准数据源本身需要修**（见下）。

## 已知缺口

1. **无并行委派**：上游的「同时开工四个 specialist」在我们这里是串行
2. **数据缺口**：财报字段、公告、新闻、股东、同业、宏观序列、预测市场
3. **基准已补齐，但 beta 仍被守卫拦住**（详见下节）

## 下一步（按优先级）

1. 给运行时加 `agent.call`（智能体互调，限制深度 1），真正复刻并行工作流
2. 修基准数据：补沪深300/中证500 日线到本地库，或在 `market.quotes` 里对异常序列做守卫（当前 000300 明显不可用）
3. 补数据：财报（东财接口）、公告（巨潮）、同业（申万行业）


## 基准数据修复（2026-12-07 补）

### 已做

1. **补齐指数日线**：`strategy/sync_index_kline.py`，从东财 push2his 拉 800 天，写入
   `~/zvt-home/data/em/em_index_1d_kdata.db` 的 `index_1d_kdata`（复用 zvt schema）：
   沪深300 / 中证500 / 上证指数 / 深证成指 / 创业板指，各 800 根，2023-08-17 ~ 2026-12-07。
2. **`calc.beta` 改走指数库**：原先默认基准 `000001` 在个股库里是**平安银行**，不是上证指数——这个坑已堵死；
   基准不存在时回退股票日线并标注 `benchmark_source`。新增 `excess_return_pct` / `benchmark_total_return_pct`。
3. **序列守卫**：单日涨跌超 ±21% 的序列（A 股不可能）直接拒绝，不喂给模型。

### 发现的更深问题

补齐指数后 beta 仍是 -0.05，于是做了一轮数据源交叉核对：

| 比较 | 相关性 | 说明 |
|---|---|---|
| 本地 600519 vs 复要 600519（同日期） | **0.993** | 个股数据是真的 |
| 本地沪深300 vs 复要沪深300 | **1.000** | 指数数据也是真的 |
| 600519 vs 000858（个股之间） | 0.73 | 个股之间有共同因子 |
| 沪深300 vs 上证指数（指数之间） | 0.93 | 指数之间有共同因子 |
| **600519 vs 沪深300（个股 vs 基准）** | **-0.04** | ← 异常 |

两组数据各自都真实，但**彼此不同步/不同源**：个股日收益与指数日收益几乎不相关。
可能原因是本地个股库在某次重建时交易日轴与指数错位（未证实），需要用同一数据源重建对齐后再验证。

### 因此加的守卫

`calc.beta` 现在：样本 ≥200 且 `|ρ| < 0.15` 时**拒绝输出 beta**，返回

```json
{"error": "个股与基准日收益相关性异常低（ρ=-0.042，样本 249），本地行情与指数可能不同源或不同步，已拒绝给出 beta",
 "diagnostics": {"correlation": -0.042, "samples": 249, "as_of": "2026-12-07"}}
```

理由：宁可说「算不了」，也不要给模型一个 0.6 的假 beta 让它写进报告。

### 下一步

用同一数据源（复要或东财）重建个股日线与指数的对齐关系，再放开守卫；
在此之前，所有「相对基准」的结论都会明确返回「不可裁定」。


## 个股与指数不同源的排查结论（2026-12-07）

### 先排除：日期轴没错

| 检查 | 结果 |
|---|---|
| 本地 600519 与复要 600519 逐日收益（按日期对齐） | **0.993** |
| 滞后扫描 ±40 个自然日 | **lag=0 最优（0.993）**，其余 ≤0.15 |
| 同一交易日重复行 | 无 |

所以不是「本地库日期错位」，数据本身没坏。

### 真正的现象

| 比较 | 相关性 |
|---|---|
| 个股之间（600519×000858 / 600036×600000 等） | 0.33 ~ 0.73 |
| 指数之间（沪深300×上证 / 中证500 / 创业板指） | 0.89 ~ 0.93 |
| **随机 119 只个股 vs 沪深300** | 均值 **0.321**，中位 0.325，最高 0.649，最低 −0.113 |
| 600519 / 000858 / 600036 等大票 vs 沪深300 | **−0.14 ~ +0.12** |

**结论**：日期轴正确，但数据源里个股与指数的共同因子很弱——多数个股相关性只有 0.3 左右（真实市场通常在 0.5~0.8），少数大票接近 0。这属于数据源特性，不是我们库的错误。

### 守卫调整为分级

原来 `|ρ|<0.15` 一律拒绝，偏严；改为：

- `|ρ| < 0.1` → **拒绝**（明显不同源，不出 beta）
- `0.1 ≤ |ρ| < 0.3` → 正常返回，但带 `low_confidence: true` 与说明
- `|ρ| ≥ 0.3` → 正常返回

实测：中国平安（601318）beta **0.468**、ρ=0.311，正常；贵州茅台（600519）ρ=−0.042，被拒绝并说明原因。


## 复核结论修正（2026-12-07 晚）

### 之前判断错了

先说清楚：此前得出的「个股与指数普遍不同源」**是错的**，原因是取样偏差——用了 10 只知名大票（茅台、五粮液、招行、平安银行等），恰好这几只在数据里与指数相关性接近 0。

### 换方法复核的结果

| 检验 | 结果 |
|---|---|
| 600 只随机股票等权组合 vs 沪深300（按季度） | 0.54 ~ 0.89；**2026Q4 仍为 0.84** |
| 随机 119 只个股 vs 沪深300 | 均值 0.321 / 中位 0.325（A 股个股噪声大，合理区间） |
| 那 10 只大票 vs 沪深300（按年） | 2020-2024 为 0.57~0.72，**2026 降到 0.20** |

**结论**：数据整体健康、联动正常；是**少数大票在 2026 年与指数脱钩**，不是全库问题。

### 对「重建」的判断

**不需要。** 本地库与复要逐日吻合 0.993，重建只会拿到同一份数据；而等权市场与指数相关性 0.84 说明数据本身可用。

### 顺带修掉的真 bug：`market.quotes` 的指数路由

之前智能体发现 `market.quotes("000300")` 返回收盘 409.6、单日 +20%——这是 `tdx_wenda` provider 对指数代码的返回错误，与个股库无关。

修复：`_market_quotes` 遇到 `000300 / 000905 / 000001 / 399001 / 399006` 时直接读本地指数库（`source: local_index`），不问 provider；同时给所有行情序列加守卫——出现单日 ±21% 以上跳变直接拒绝返回。

实测：

```
000300 -> name=沪深300, count=30, last_close=3994.11, source=local_index
399006 -> name=创业板指, count=30, last_close=2301.07, source=local_index
```

新增 4 项单测（`backend/tests/test_market_guard.py`），全量 32 项通过。

## 行情与数据源分流（2026-12-07 最终版）

### 结论：tdx_wenda 只保留「财务」，行情不再走它

实测三源：

| 能力 | tdx_wenda | tdx_tqlex | 复要 | 本地库 |
|---|---|---|---|---|
| 个股行情 | 20 根 / OHLC 全 null / 4.4s | 全字段 / 0.4s | 1s/只 | 1500+ 根 / 毫秒 |
| 指数行情 | ❌ 000300 返回 409.6 | ❌ 不支持 | ⚠️ 需 .SH | ✅ 800 根 |
| 财务 | ✅ PE/PB/ROE/营收同比（5 项） | ⚠️ 3 项 | ⚠️ 2 项 | — |
| 公告 | ❌ | ❌ | ❌ | — |

### 改动

`market.quotes` 路由顺序：

```
指数代码 → 本地指数库（em_index_1d_kdata.db）
A 股个股 → 本地不复权日线（em_stock_1d_kdata.db，返回 price_basis="不复权"）
         → 本地缺失时：tdx_tqlex → 当前 provider
```

实测：

```
600519 → 60 根，close=1532.88，OHLC 齐全，source=local_kline，price_basis=不复权
000300 → 60 根，close=3994.11，source=local_index
```

**副作用（好的那种）**：智能体拿到的现价从后复权的 13,615 变回真实的 1,532.88，不再有「同一只票两个价格」的困惑。

`market.fundamentals` 保持走 `tdx_wenda`（财务字段最全）。

### 工具页与数据源页

- `TOOL_REQUIRES["market.quotes"]` 改为 `local_quotes`，工具页显示「本地日线优先（缺失回退 tdx_wenda）」，依赖状态按本地库是否存在判定，不再被 provider 状态绑架
- 数据源页新增「各数据源能力对照（实测）」表格，把上表直接摆在页面上，避免再出现「tqlex 为什么不在工具列表里」这类疑问——它是数据源，不是工具

## 数据源列表清理（2026-12-07）

`mock` 不再出现在「数据源」页：`registry.available_providers()` 只返回
`fuyao / tdx_wenda / tdx_tqlex / wind_mcp`。

`get_provider("mock")` 仍然可用——单测和「未配置任何 provider」时的兜底还依赖它，
只是不再作为可选项暴露给用户。

## 提示词切到 Pro 版（2026-12-08）

之前 5 个智能体的 role 是按上游英文 specs（`specs/agents/*.md`）**自己改写**的，
没有用本机 Pro 部署还原出来的那套。现在换成 Pro 正文，落在 `strategy/replica_prompts.py`。

| 智能体 | 现在用的提示词 | 来源 |
|---|---|---|
| `custom_ta_equity` | 基本面分析师 | Pro（日志还原） |
| `custom_ta_quant` | 市场分析师 | Pro（日志还原） |
| `custom_ta_risk` | 风险治理经理 | Pro（日志还原） |
| `custom_ta_full` | 研究经理 | Pro（日志还原） |
| `custom_ta_macro` | 宏观策略 | 自研（Pro 日志只跑过市场/基本面两个分析师，没有宏观提示词可还原） |
| `custom_ta_technical` / `thesis` / `scenario` | 技术面 / 论点证伪 / 情景推演 | 自研扩展视角 |

移植时只改两处，其余逐字保留：Pro 的工具名（`get_stock_market_data_unified` 等）换成本项目真实拥有的工具；
去掉日志尾部的 `trace=-` 标记。

### 行为变化（重要）

Pro 版明确禁止「买入 / 卖出 / 持有」这类动作词，只允许「偏多 / 偏空 / 中性」。
为了保住原来的五档可比性，主笔输出采用**双写法**（2026-12-08 定案）：

```
**研究倾向：中性（对应五档：持有；适用尺度：以未来 1–3 个月为主，6–12 个月为辅）**
```

映射规则写死在提示词里，不允许模型自由发挥：

| 研究倾向 | 对应五档 |
|---|---|
| 强偏多 | 买入 |
| 偏多 | 增持 |
| 中性 | 持有 |
| 偏空 | 减持 |
| 强偏空 | 卖出 |

这是**本项目的兼容扩展**，Pro 原文只有研究倾向、不含五档词；其余小节仍按 Pro 的
研究摘要 / 支撑证据 / 关键分歧 / 主要风险 / 信息缺口 / 后续观察点组织。

### 复核方式

```bash
cd backend && ~/.hermes/hermes-agent/venv/bin/python ../strategy/seed_replica_agents.py
```

按 agent_id upsert，改完立即生效（智能体配置每次运行时从库里读，不需要重启服务）。
