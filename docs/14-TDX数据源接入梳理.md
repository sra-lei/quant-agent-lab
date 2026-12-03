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
