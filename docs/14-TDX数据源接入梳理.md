# 14 - TDX 数据源接入梳理

> 日期：2026-12-03　参考：[TDX-finance-mcp-plugin-v3 README](https://github.com/adambbhe/TDX-finance-mcp-plugin-v3)
> 目的：搞清「我们现在接的 TDX」和「TDX 实际提供的」之间差了什么

---

## 0. 结论先行

**我们现在只接了 TDX 的一个工具（问小达自然语言查询），而 TDX 还提供一套结构化 HTTP API（TQLEX），同一个 token 实测可用、能力更强。**

- `tdx_wenda` ✅ 可用 —— 但它是单工具、自然语言、要解析文本
- `tdx_mcp` ❌ 必然失败 —— 它调的工具在服务端根本不存在
- TQLEX ✅ 实测可用 —— 结构化、快、能力覆盖广，但**尚未接入**

---

## 1. 我们当前接的是什么（实测）

```
端点: https://mcp.tdx.com.cn:3001/mcp
协议: MCP streamable HTTP（initialize → tools/list → tools/call）
认证: Header  tdx-api-key: TDX-7b...
      Header  Mcp-Session-Id: <服务端返回的会话号>
```

**`tools/list` 实测结果：服务端只暴露 1 个工具**

| 工具名 | 说明 |
|---|---|
| `tdx_wenda_quotes` | 通达信问小达 MCP 服务，面向金融投资领域的专业数据接口；**每次查询仅支持单个品种** |

### 这解释了两件事

| 适配器 | 调用的工具名 | 结果 |
|---|---|---|
| `app/data/tdx_wenda.py` | `tdx_wenda_quotes`（把问题拼成自然语言） | ✅ 能用 |
| `app/data/tdx_mcp.py` | `kline` / `realtime_quote` / `announcement` / `market_breadth` | ❌ **400**，这些工具不存在 |

**所以「tdx_mcp 连不上」不是配置问题，是它按一套不存在的工具契约在调用。**
设置页把它标红是准确的，不是误报。

---

## 2. README 描述的是另一套东西：TQLEX HTTP API

注意：这个仓库虽然叫 "MCP plugin"，但它**不走 MCP 协议**，而是普通 HTTP POST + Entry 路由。

### 两个服务器

| # | 地址 | 用途 | 涉及工具 |
|---|---|---|---|
| 1 | `http://tdxhub.icfqs.com:7615/TQLEX` | F10 基本面、行情、K线、选股、指标 | 6 个 |
| 2 | `https://ai.icfqs.com:8965/v1/rag-entity-retrieve` | RAG 代码/名称检索 | 1 个 |

### 认证

```
Content-Type: application/json
token: TDX-xxxxxxxx
```

与我们 `.env` 里的 `TDX_MCP_TOKEN` 同格式（`TDX-` 前缀）。

### 8 个工具

| # | 工具 | Entry | 能力 |
|---|---|---|---|
| 1 | `tdx_api_data` | `TdxSharePCCW.*` | F10 基本面（盈利预测/公司概况/热点题材/龙虎榜/股东/分红…） |
| 2 | `tdx_quotes` | `TdxShare.PBHQInfo` | 实时行情、五档盘口 |
| 3 | `tdx_kline` | `TdxShare.PBFXT` | K 线（多周期） |
| 4 | `tdx_lookup_stock` | RAG（服务器2） | 代码/名称检索 |
| 5 | `tdx_screener` | `JNLPSE:wendaQuery` | 自然语言选股 |
| 6 | `tdx_indicator_select` | `NLPSE:InfoSelectV2` | 指标选择与查询 |
| 7 | `tdx_index_list` | 本地内置 | 100 个主要指数清单 |
| 8 | `tdx_industry_list` | 本地内置 | 503 个行业板块目录（一级30/二级128/三级345） |

### README 里的三条硬警告

1. **Entry 名 ≠ 工具名**，不要根据工具名猜 Entry
2. **请求体格式有三种**：`{Params:[...]}` / 结构化对象 / 数组
3. **两个服务器**，不要假设都发同一地址

### v3 删掉了 4 个 Wenda 工具

`wenda_news_query` / `wenda_report_query` / `wenda_notice_query` / `wenda_macro_query`
—— 长期返回 `401 need login`，功能已迁到 F10 模块。

**含义：问小达这条路本身在退化，不适合作为长期唯一数据源。**

---

## 3. 实测：TQLEX 用我们的 token 直接可用

### 3.1 实时行情（PBHQInfo）

```json
{"HQDate":"20261203","HQTime":"133821","Close":1481.78,"Open":1477.02,
 "MaxP":1482.95,"MinP":1466,"Now":1473.8,"Volume":"18511","Amount":2.73e9,
 "HSL":0.148,"SYL":21.43,"ZSZ":1.84e12}
```

盘中实时（13:38:21），字段齐全：现价、换手率、市盈率、总市值。

### 3.2 日 K（PBFXT）

```json
{"ListHead":{"ItemHead":["Data","Second","Open","High","Low","Close",...]},
 "ListItem":[{"Item":["20261202","0","1470.58","1494.74","1462.00","1481.78",...]}]}
```

结构化数组，可直接落库，不需要解析自然语言表格。

### 3.3 ⚠️ TQFlag（复权）实测不生效

README 声称：`0`=不复权、`11`=前复权（默认）、`12`=后复权。

实测 600519：

| TQFlag | 2026-12-02 收盘 | 2026-12-03 收盘 |
|---|---|---|
| 0（不复权） | 1481.78 | 1473.75 |
| 12（后复权） | **1481.78** | **1473.75** |

**两者完全相同，说明该参数被服务端忽略，返回的始终是不复权数据。**

对比 akshare `adjust="hfq"` 的 2026-12-02 收盘是 **13161.93**（8.9 倍）。

**结论：TQLEX 目前只能替代「不复权日线」和「实时行情」，替代不了后复权序列。**

---

## 4. 两条路对比

| 维度 | 问小达 MCP（现状） | TQLEX HTTP（未接入） |
|---|---|---|
| 协议 | MCP streamable HTTP | 普通 HTTP + JSON |
| 工具数 | **1** | **8** |
| 参数 | 自然语言，返回文本表格需解析 | 结构化（code / setcode / period） |
| 速度 | 0.6–2s | 实测 ~200ms（README 报 87–190ms） |
| 稳定性 | 低（20 交易日上限、解析脆弱） | 高（字段固定） |
| 基本面 | 弱（靠问句凑） | F10 全模块 |
| 龙虎榜/资金流 | ❌ | ✅（`jyds/ztfx·dzjy·rzrq·zjlx`） |
| 智能选股 | ❌ | ✅ |
| 指数/行业清单 | ❌ | ✅ 本地固化 |
| 公告 | ❌ | ❌（v3 已移除 notice 工具） |
| 后复权日线 | ❌ | ❌（TQFlag 不生效） |

---

## 5. 建议

### 立即（低成本）

1. **把 `tdx_mcp.py` 下线或标注"不可用"** —— 它调的是不存在的工具，留着只会在设置页常红、误导判断。
2. 设置页的 `tdx_mcp` 卡片注明真实原因：**服务端未提供该组工具**，而非"连接失败"。

### 中期（有价值）

3. **新增 `app/data/tdx_tqlex.py`**，实现 provider 契约：

| 方法 | 用哪个 Entry | 状态 |
|---|---|---|
| `quotes` | `TdxShare.PBHQInfo` | ✅ 已验证 |
| `quotes`（历史） | `TdxShare.PBFXT`（不复权） | ✅ 已验证 |
| `fundamentals` | `TdxSharePCCW.*`（`yzyq`/`gsgk`） | 待验证 |
| `announcements` | ❌ 无 | 维持不可用 |
| `market_breadth` | 需确认（可能走 `tdx_indicator_select` 或 screener） | 待验证 |

4. `tdx_wenda` 保留为自然语言兜底（选股、模糊查询）。

### 与当前 hfq 重建的关系

**不冲突**：TQLEX 只能给不复权，后复权仍要靠 akshare。
但可考虑：**用 TQLEX 的 PBFXT 补 raw 表**（比 akshare 快且稳定），akshare 只负责 hfq。

---

## 6. 待验证

| # | 事项 | 怎么验 |
|---|---|---|
| 1 | F10 是否可用（`tdx_api_data`） | 按 README 的 `{Params:[...]}` 格式打 `TdxSharePCCW.tdxf10_gg_ybpj` |
| 2 | 市场宽度怎么取 | 试 `NLPSE:InfoSelectV2` 问"今日涨跌家数" |
| 3 | PBFXT 一次能拉多少根 | `WantNum=2000` 试全历史，看是否分页 |
| 4 | 板块指数（881xxx）能否取 | `tdx_quotes code="881002" setcode="1"` |
| 5 | 公告去哪找 | 通达信无，需另找源（交易所公告、巨潮） |

---

## 7. 落地情况（2026-12-03 已实现）

### 7.1 `tdx_mcp` 已下线

- `app/data/tdx_mcp.py` **已删除**（git 历史可恢复）
- 从 `registry.available_providers()` 移除，设置页不再出现
- 删除原因写进代码注释：它调用 `kline` / `realtime_quote` / `announcement` / `market_breadth`
  四个工具，而 MCP 服务端只暴露 `tdx_wenda_quotes` 一个，**必然 400**

### 7.2 新增 `app/data/tdx_tqlex.py`

| 方法 | 实现 | 状态 |
|---|---|---|
| `health()` | `TdxShare.PBHQInfo` 取 600519 现价 | ✅ 70ms |
| `quotes(codes, start, end)` | `TdxShare.PBFXT` 日线，单页 700 根、`Startxh` 翻页最多 3 页 | ✅ |
| `fundamentals(codes, period)` | `PBHQInfo` 的 `ProInfo.PETTM` + `ExtInfo.MGJZC` 算 PB | ✅（ROE/增速返回 None） |
| `announcements()` | — | ❌ 抛 `ProviderError`，不伪造 |
| `market_breadth()` | — | ❌ 抛 `ProviderError`，不伪造 |

配套改动：

- `app/config.py` 新增 `tdx_tqlex_endpoint`，默认 `http://tdxhub.icfqs.com:7615/TQLEX`
- 复用 `TDX_MCP_TOKEN` 作为 token（同一把 key，已验证）
- `tool_health.PROVIDER_META` 增加 TQLEX 条目，写明限制

### 7.3 实测对比

| 数据源 | health 耗时 | 说明 |
|---|---|---|
| tdx_wenda | 689–1210ms | 自然语言，需解析 |
| **tdx_tqlex** | **70ms** | 结构化 JSON |

**当前 `DATA_PROVIDER` 仍是 `tdx_wenda`**，未切换——因为 TQLEX 没有市场宽度，
切换会让 `market.breadth` 直接失效。切换前必须先解决宽度来源。

---

## 8. 待验证事项（下一轮）

| # | 事项 | 结论/线索 | 优先级 |
|---|---|---|---|
| 1 | **F10 分报告期数据的列语义** | `TdxSharePCCW.tdxf10_gg_ybpj` + `{Params:[code,"yzyq"]}` 已验证 `ErrorCode=0`，返回 2 个 ResultSet，列名是 `T003/T005/T024/T025/T031...`，**含义未确认**，暂时只透传不映射 | 高（要基本面必过这关） |
| 2 | **后复权怎么拿** | `TQFlag=12` 实测与 `0` 返回相同，参数被服务端忽略 → **TQLEX 拿不到后复权**，仍需 akshare，或自算复权因子 | 高 |
| 3 | **市场宽度替代方案** | TQLEX 无聚合接口；`NLPSE:InfoSelectV2` 返回的是**逐股**指标（5000+ 行），要自己做聚合，代价大 | 高（挡住 provider 切换） |
| 4 | **公告数据源** | 通达信已移除 Wenda 公告工具，TQLEX 也没有 → 需另接交易所公告或巨潮资讯 | 中 |
| 5 | **PBFXT 更早历史** | 已验 700/页、`Startxh` 翻页有效（2024→2021）；2020 以前是否可达未测 | 低 |
| 6 | **板块清单是否内置** | `881002` 行情已验证可取；503 条行业清单要不要像插件那样固化进代码，未定 | 低 |
| 7 | **是否切换 active provider** | 取决于 #2/#3；建议先补宽度再加一个「主备」「按能力路由」的开关（见 docs/13 §9.4） | 中 |
| 8 | **用 TQLEX 替代 akshare 拉 raw 表** | TQLEX 约 200ms/只，比 akshare 快且稳定；可只让它负责不复权日线，akshare 只负责 hfq | 中 |

