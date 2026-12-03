# 12 - Agent 读取二买信号：工具接入方案

> 状态：**待实现（设计定稿）**　日期：2026-12-03　上游文档：`11-二买信号接入方案.md`
>
> 目标：让智能体在运行时能直接查日线二买信号，支持「今天哪几只值得看」「这只和上周比有什么变化」这类追问。

---

## 1. 核心原则

**不是「把数据喂给模型」，而是给模型三个受控的查询工具。**

模型只决定「调哪个工具、传什么参数」；SQL 写死在仓库层，模型碰不到数据库。

| 原则 | 理由 |
|---|---|
| 模型不写 SQL | 防注入、防幻觉，结果可复现 |
| 复用 `repo.er_mai` | 与页面同一套查询函数 → 页面和 Agent 数字必然一致 |
| 返回值必须裁剪 | 工具结果会拼进模型上下文并被截断 |
| 只读、幂等 | Agent 反复调用不能产生副作用 |

---

## 2. 调用链（现状标注）

```
POST /api/agents/{id}/run                                    ✅ 已有
   ↓
run_config_agent(config, input, ctx)                          ✅ 已有
   ├─ build_prompt()：role / profile / task / workflow + 输入   ✅
   ├─ tools = openai_tools(config["tools"])                   ✅
   │     └─ CATALOG[key] → OpenAI function calling schema
   ↓
循环（最多 MAX_TOOL_ROUNDS 轮）：
   llm.complete(system, user, tools)                          ✅ 已有
   ├─ tool_calls: [{name:"ermai__today", arguments:{date}}]
   │     ↓ key_from_function_name()  ermai__today → ermai.today
   │     ↓ 白名单：不在本 agent 的 tools 里 → 拒绝
   │     ↓ execute_tool(ctx, key, args)                       ✅ 已有
   │           └─ HANDLERS[key](ctx, args) → dict              ❌ 缺
   │                 └─ repo.er_mai.*                         ✅ 已有
   │     ↓ 结果拼回 transcript（硬截断 6000 字符）
   └─ 无 tool_calls → 取最终文本，结束
   ↓
写 AgentReport + token/轮数/工具 trace                        ✅ 已有
```

**要写的只有两处**：`agents/tools.py` 的 `CATALOG` 三条声明、`agents/tool_handlers.py` 的三个 handler。编排层、白名单、trace、落库全部复用。

---

## 3. 工具契约

### 3.1 `ermai.today` — 当日信号

**args_schema**

```json
{
  "type": "object",
  "properties": {
    "date":         {"type": "string",  "description": "交易日 YYYY-MM-DD；留空取最近一个有信号的交易日"},
    "tag":          {"type": "string",  "description": "板块名，如「医药生物」"},
    "min_strength": {"type": "number",  "description": "力度下限：0.05=中信号，0.10=强信号"},
    "limit":        {"type": "integer", "description": "返回条数，默认 10，上限 20"}
  }
}
```

**返回**

```json
{
  "trade_date": "2026-12-02",
  "total": 42,
  "shown": 10,
  "summary": {"hot": 3, "warm": 12, "tag_count": 14},
  "items": [
    {"code": "301089", "name": "拓新药业", "tag": "医药生物",
     "strength": 0.169, "tier": "hot", "pct_3d": -2.05,
     "ma20_gap_pct": 6.9, "watch_status": null}
  ],
  "note": "仅展示力度前 N 只；完整列表见页面 /ermai"
}
```

### 3.2 `ermai.stock` — 单只详情

**args_schema**：`code`（必填）、`date`

**返回**：单只指标 + 止损建议 + 历史出现次数 + 最近 5 根 K 线

```json
{
  "code": "301089", "name": "拓新药业", "trade_date": "2026-12-02",
  "strength": 0.169, "tier": "hot", "pct_3d": -2.05,
  "ma5": 22.45, "ma20": 20.58, "ma20_gap_pct": 6.9,
  "stop_suggest": {"fractal_low": 20.01, "stop_loss": 19.61, "source": "分型低点×0.98"},
  "history_count_30d": 2,
  "kline_tail": [{"date": "2026-12-02", "close": 22.0}],
  "watch": {"status": "held", "entry_price": 22.0} 
}
```

### 3.3 `ermai.review` — 复盘统计

**args_schema**：`from`、`to`、`horizon`（默认 5）

**返回**：胜率、平均收益、平均超额、按力度分档、按板块 Top 5

```json
{
  "horizon": 5, "samples": 631, "days": 29,
  "win_rate": 41.1, "avg_return": -1.33, "avg_excess": -0.06,
  "by_tier": [{"tier": "hot", "samples": 88, "win_rate": 45.2, "avg_excess": 0.31}],
  "by_tag_top5": [{"tag": "医药生物", "samples": 61, "win_rate": 49.2}],
  "note": "胜率=后 5 个交易日绝对收益>0；主口径按交易日等权"
}
```

---

## 4. 裁剪规则（关键）

工具返回值会被拼进上下文并 **硬截断 6000 字符**。超了模型会拿到半句话，所以必须在 handler 里先裁。

| 工具 | 裁剪 |
|---|---|
| `ermai.today` | `limit` 默认 10、上限 20；只回关键字段 |
| `ermai.stock` | K 线只回最近 5 根；历史只回出现次数 |
| `ermai.review` | 板块只回 Top 5；明细不回 |

**页面要给人看全量，工具要喂给机器——两个接口的粒度必须分开。**

---

## 5. 实现要点

```python
def _ermai_today(_ctx, args):
    from app.repo import er_mai
    limit = min(int(args.get("limit") or 10), 20)
    try:
        date = args.get("date")
        if not date:
            dates = er_mai.list_dates(1)
            if not dates:
                return {"total": 0, "items": [], "note": "信号库为空"}
            date = dates[0]["trade_date"]
        items = er_mai.list_signals(date, args.get("tag"),
                                    args.get("min_strength"), limit)
        return {...}
    except er_mai.SourceUnavailable as exc:
        return {"error": f"信号库不可用：{exc}"}
```

三条硬约束：

1. **异常一律转 `{"error": ...}`**，不抛出去——一次查询失败不能把整轮分析废掉。
2. **handler 内部才 import**（与 `_zvt_*` 现有写法一致），避免模块级循环依赖。
3. **只读**：不提供任何写操作（不建仓、不改 watch、不触发跑批）。

---

## 6. 边界（明确不做）

| 不做 | 理由 |
|---|---|
| 让 Agent 触发跑批 | 策略脚本是全市场扫描，耗时 30+ 分钟，不适合在对话里跑 |
| 让 Agent 写持仓/备注 | 用户数据只能由用户改，模型误写代价高 |
| 实时行情 | 那是 `zvt.kline` 的职责，两个工具职责不重叠 |
| 全量 42 条返回 | 会挤掉其它工具结果，模型反而变差 |

---

## 7. 验收标准

- [ ] 智能体编辑器的工具下拉出现「二买信号」三项，可勾选
- [ ] 配了工具的 Agent 跑一次，拿到的数字与 `/ermai` 页面一致
- [ ] 未配置该工具的 Agent 调用时被白名单拒绝
- [ ] 信号库缺失时返回 `{"error": ...}` 而非 500
- [ ] 运行记录 trace 里能看到工具名、参数与结果摘要
- [ ] 一次 `ermai.today` 返回序列化后 < 3000 字符

---

## 8. 待定

1. `ermai.today` 默认返回 **Top 10** 还是 **Top 20**？
   - 10：上下文余量大，模型有空间分析
   - 20：信息更全，但容易挤掉其它工具结果
   - 建议默认 10，模型可显式传 `limit`
2. 是否需要 `ermai.health`（让 Agent 自检数据健康）？建议**不要**——数据健康是运维指标，不该进模型判断链。

---

## 9. 工作量

| 文件 | 改动 |
|---|---|
| `backend/app/agents/tools.py` | +3 条 `ToolSpec` |
| `backend/app/agents/tool_handlers.py` | +3 个 handler，+3 行 `HANDLERS` 注册 |
| `docs/11` | P3 状态由「未做」改为「见 12」 |

约 100 行，不动现有编排逻辑。
