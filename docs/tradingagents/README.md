# TradingAgents 资产还原（2026-12-07）

本机 `/home/ubuntu/trading-agents-v2` 是 TradingAgents Pro 的 docker-compose 部署。**容器没在跑、镜像不在本机、Docker Hub 当前不可达**，但它的运行日志把智能体提示词和工作流拓扑完整打了出来，因此可以把「定义与编排」还原出来复用。

还原脚本：`~/.hermes/cache/scratch/extract_ta.py`（纯正则解析日志，不依赖它跑起来）。

## 产物

| 文件 | 内容 |
|---|---|
| `workflow.json` | 20 个节点、29 条边、实测执行序列 |
| `prompts.md` | 10 段智能体提示词全文 |

## 工作流拓扑

```mermaid
graph TD
  start --> parallel_analysts
  parallel_analysts --> index_analyst & sector_analyst & market_analyst & fundamentals_analyst & news_analyst & social_analyst
  index_analyst & sector_analyst & market_analyst & fundamentals_analyst & news_analyst & social_analyst --> merge_analysts
  merge_analysts --> debate
  debate --> bull_researcher & bear_researcher
  bull_researcher --> debate
  bear_researcher --> debate
  debate --> research_manager
  research_manager --> trader
  trader --> risk_debate
  risk_debate --> risky_analyst & safe_analyst & neutral_analyst
  risky_analyst --> risk_debate
  safe_analyst --> risk_debate
  neutral_analyst --> risk_debate
  risk_debate --> risk_manager
  risk_manager --> end
```

实测执行序列（2026-07-13 那次 `002050` 分析，标准深度：辩论 1 轮、风险 2 轮）：

```
基本面分析师 / 市场分析师（并行）
→ 看多研究员 ⇄ 看空研究员（辩论）
→ 研究经理
→ 交易员
→ 激进 / 保守 / 中性（风险辩论 ×2）
→ 风险经理（裁判，输出 JSON）
```

## 提示词设计要点（值得直接借鉴）

1. **分析师只给证据，不给指令**：每段提示词都有「禁止输出」清单——买卖建议、目标价、止损止盈、仓位比例、执行节奏。分析节点和决策节点职责严格切开。
2. **区分事实层级**：要求把「已验证事实 / 合理推断 / 未证实信息」分开写，证据不足必须标注“数据缺失/待验证”，不得编造。
3. **输出格式固定**：分析师五段式 Markdown（核心观察/关键证据/影响评估/待验证问题），最终风险经理强制输出 **JSON**，便于系统解析入库。
4. **工具收敛**：不堆工具，用 `get_stock_market_data_unified`、`get_stock_fundamentals_unified` 两个统一入口收敛数据获取。

## 已知缺口

| 缺口 | 原因 |
|---|---|
| `trader` 提示词正文 | 只打印了长度（1032 字符），未打印内容 |
| `index / sector / news / social` 分析师 | 本次只选中 market + fundamentals，其余未运行 |
| 辩论轮数、深度等参数 | 仅见于一行日志：`分析深度: 标准, 辩论轮数: 1, 风险轮数: 2` |
| 工具实现 | 数据源代码在镜像里，日志只暴露工具名 |

补齐方式：换一台能拉镜像的机器，选中全部分析师再跑一次，日志会输出剩下的提示词；或对照上游开源仓库 `TradingAgents-CN`。

## 对 quant-agent-lab 的意义

拓扑可以照搬，**短板在数据工具，不在编排**：

| TA 节点 | 我们现有能力 | 状态 |
|---|---|---|
| market_analyst | `market.quotes` / `zvt.kline` / `calc.indicators` | 有数据 |
| fundamentals_analyst | `market.fundamentals` | ⚠️ zvt 财务数据为空 |
| news / social | 无 | ❌ 缺数据源 |
| 多空辩论 / 风险辩论 | 现有 12 个智能体里没有对应角色 | 需新建 |
| 最终结构化结论 | 报告页支持 Markdown | 需加 JSON 输出约束 |

**建议**：先做「市场分析师 + 基本面分析师 → 研究经理」三段（数据够、可验证），多空辩论在有可靠数据后再上。不要一上来就把 19 个节点全铺开——那会重演「说得比做得多」的问题。
