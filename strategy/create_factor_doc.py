#!/usr/bin/env python3
"""Create Feishu doc with zvt factor catalog + strategy descriptions."""
import json, os, sys
sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")

from lark_oapi import Client, AccessTokenType
from lark_oapi.core.enum import HttpMethod
from lark_oapi.core.model.base_request import BaseRequest
import os as _os
try:
    from dotenv import load_dotenv as _load_dotenv
    _load_dotenv(_os.path.expanduser("~/zvt-home/.env"))
except Exception:
    pass

APP_ID = _os.environ.get("FEISHU_APP_ID", "")
APP_SECRET = _os.environ.get("FEISHU_APP_SECRET", "")
client = Client.builder().app_id(APP_ID).app_secret(APP_SECRET).build()

def req(method, uri, body=None):
    http = HttpMethod.GET if method == "GET" else HttpMethod.POST
    b = BaseRequest.builder().http_method(http).uri(uri).token_types({AccessTokenType.TENANT})
    if body: b = b.body(body)
    r = client.request(b.build())
    raw = getattr(r, "raw", None)
    if raw and hasattr(raw, "content"):
        return json.loads(raw.content)
    return {}

def h2(text):
    return {"block_type": 4, "heading2": {"elements": [{"text_run": {"content": text}}]}}

def h3(text):
    return {"block_type": 5, "heading3": {"elements": [{"text_run": {"content": text}}]}}

def h4(text):
    return {"block_type": 6, "heading4": {"elements": [{"text_run": {"content": text}}]}}

def txt(content):
    return {"block_type": 2, "text": {"elements": [{"text_run": {"content": content}}]}}

def bullet(content, bold_prefix=None):
    els = []
    if bold_prefix:
        els.append({"text_run": {"content": bold_prefix, "text_element_style": {"bold": True}}})
        els.append({"text_run": {"content": content}})
    else:
        els.append({"text_run": {"content": content}})
    return {"block_type": 12, "bullet": {"elements": els}}

def div():
    return {"block_type": 22, "divider": {}}

def main():
    print("创建文档...")
    r = req("POST", "/open-apis/docx/v1/documents", {"title": "zvt 因子手册（含选股策略说明）"})
    doc_id = r.get("data", {}).get("document", {}).get("document_id", "")
    if not doc_id:
        print("❌ 失败:", r.get("msg", ""))
        return
    
    blocks = []
    blocks.append(h2("zvt 因子手册"))
    blocks.append(txt("zvt v0.13.5 内置因子分类及选股策略说明"))
    blocks.append(div())
    
    # ============== 1. 缠论类 ==============
    blocks.append(h2("一、缠论类因子"))
    
    blocks.append(h4("ZenFactor / Stock1dZenFactor"))
    blocks.append(txt("选股策略：基于缠论的笔-段-中枢体系，检测底分型(bi_di)和顶分型(bi_ding)信号，通过fenxing_power(分型力度)排序。"))
    blocks.append(bullet("filter_result 含义: 无直接filter_result，需自行判断 bi_di=True 为底分型信号"))
    blocks.append(bullet("适合：二买/类二买筛选、顶底识别"))
    
    blocks.append(h4("TopBottomFactor"))
    blocks.append(txt("选股策略：取N日(默认20)滚动窗口的最高价和最低价作为上轨和下轨。价格触及上轨为顶，下轨为底。"))
    blocks.append(bullet("filter_result 含义: 无filter_result，输出 top(阶段高点) 和 bottom(阶段低点) 列"))
    blocks.append(bullet("适合：震荡区间识别、支撑压力位判断"))
    
    blocks.append(h4("TrendingFactor"))
    blocks.append(txt("选股策略：继承 ZenFactor，额外通过 Accumulator 判断趋势状态，filter_result 表示是否处于上升趋势。"))
    blocks.append(bullet("filter_result=True: 上升趋势良好"))
    blocks.append(bullet("适合：强势股跟踪、趋势确认"))
    
    blocks.append(h4("ShakingFactor"))
    blocks.append(txt("选股策略：继承 ZenFactor，识别盘整震荡走势。shaking_range=0.5 表示价格波动在±0.5%范围内为震荡。"))
    blocks.append(bullet("filter_result: 无直接filter_result，通过 current_merge_zhongshu 判断是否有中枢"))
    blocks.append(bullet("适合：盘整区间识别、中枢突破预期"))
    
    blocks.append(h4("Index1dZenFactor / Stock1wkZenFactor"))
    blocks.append(txt("和 ZenFactor 逻辑一致，但应用于不同数据范围：指数日线 / 个股周线。"))
    blocks.append(div())
    
    # ============== 2. 均线类 ==============
    blocks.append(h2("二、均线类因子"))
    
    blocks.append(h4("MaFactor"))
    blocks.append(txt("选股策略：计算N日均线(默认MA5/MA10/MA20/MA60/MA120/MA250)，作为基础均线数据。"))
    blocks.append(bullet("filter_result: 无直接filter_result，输出各周期均线值"))
    blocks.append(bullet("适合：作为其他因子的基础数据源"))
    
    blocks.append(h4("CrossMaFactor"))
    blocks.append(txt("选股策略：短期均线在长期均线之上为多头排列。默认判断 MA5 > MA10 > MA20 > MA60。"))
    blocks.append(bullet("filter_result=True: 均线多头排列（短>长）"))
    blocks.append(bullet("适合：趋势跟踪、多头行情确认"))
    
    blocks.append(h4("VolumeUpMaFactor"))
    blocks.append(txt("选股策略：放量+均线条件。参数：turnover_threshold=3亿(成交额)，vol_windows=30日(量能窗口)，up_intervals=40(上涨周期)。"))
    blocks.append(bullet("filter_result=True: 满足放量+均线突破条件"))
    blocks.append(bullet("适合：量价突破信号"))
    
    blocks.append(h4("CrossMaVolumeFactor"))
    blocks.append(txt("选股策略：继承 VolumeUpMaFactor，在量能条件基础上叠加均线交叉确认，增加信号的可靠性。"))
    blocks.append(bullet("filter_result=True: 均线多头 + 放量确认"))
    blocks.append(bullet("适合：趋势+量能双重确认的突破信号"))
    
    blocks.append(h4("MaStatsFactor"))
    blocks.append(txt("选股策略：计算均线统计特征，包括均线距离(distance)、面积(area)、多头/空头持续天数(count)。"))
    blocks.append(bullet("live=True: MA5 > MA10 (短期多头)"))
    blocks.append(bullet("count: 多头/空头持续天数"))
    blocks.append(bullet("distance: (MA5-MA10)/close，表示均线发散程度"))
    blocks.append(bullet("适合：均线形态分析、趋势强度量化"))
    
    blocks.append(h4("TFactor"))
    blocks.append(txt("选股策略：继承 MaStatsFactor，可自定义窗口参数的综合均线因子。"))
    blocks.append(bullet("适合：自定义均线策略的模板"))
    blocks.append(div())
    
    # ============== 3. MACD类 ==============
    blocks.append(h2("三、MACD类因子"))
    blocks.append(txt("所有MACD类因子默认参数：快线12日、慢线26日、信号线9日"))
    
    blocks.append(h4("MacdFactor"))
    blocks.append(txt("选股策略：计算MACD指标(DIF/DEA/MACD柱)，同时计算live(多空状态)和count(状态持续天数)。"))
    blocks.append(bullet("live=1: DIF > DEA (多头)"))
    blocks.append(bullet("live=0: DIF < DEA (空头)"))
    blocks.append(bullet("count: 当前状态持续天数"))
    blocks.append(bullet("适合：MACD基础分析"))
    
    blocks.append(h4("BullFactor"))
    blocks.append(txt("选股策略：筛选出MACD处于多头状态的股票(DIF > DEA)。"))
    blocks.append(bullet("filter_result=True: MACD多头"))
    blocks.append(bullet("适合：中期趋势向上的股票筛选"))
    
    blocks.append(h4("KeepBullFactor"))
    blocks.append(txt("选股策略：在 BullFactor 基础上，要求连续N天(默认10)保持多头状态。"))
    blocks.append(bullet("filter_result=True: 连续10天以上MACD多头"))
    blocks.append(bullet("适合：强势持续上涨的股票"))
    
    blocks.append(h4("GoldCrossFactor"))
    blocks.append(txt("选股策略：MACD金叉信号 — DIF从下往上突破DEA的瞬间。"))
    blocks.append(bullet("filter_result=True: 当日MACD金叉"))
    blocks.append(bullet("适合：趋势转折点捕捉、金叉买入信号"))
    
    blocks.append(h4("LiveOrDeadFactor"))
    blocks.append(txt("选股策略：MACD死叉后空头持续一段时间再转为多头的转折点。pattern=[-5,1]表示空头至少5天后转为多头1天以上。"))
    blocks.append(bullet("filter_result=True: 空转多转折点"))
    blocks.append(bullet("适合：下跌后的底部反转确认"))
    blocks.append(div())
    
    # ============== 4. 技术形态类 ==============
    blocks.append(h2("四、技术形态类因子"))
    
    blocks.append(h4("TechnicalFactor"))
    blocks.append(txt("所有技术因子的基类，加载K线数据(open/close/high/low/volume)。本身不做选股，为子类提供基础设施。"))
    
    blocks.append(h4("Stock1dMaFactor / Stock1dMaStatsFactor"))
    blocks.append(txt("分别是 MaFactor 和 MaStatsFactor 的个股日线实体表，用于持久化因子计算结果。"))
    blocks.append(div())
    
    # ============== 5. 基本面类 ==============
    blocks.append(h2("五、基本面类因子"))
    
    blocks.append(h4("FinanceBaseFactor"))
    blocks.append(txt("选股策略：基础财务因子，加载资产负债表/利润表/现金流表数据。需要先同步财报数据。"))
    blocks.append(bullet("适合：基本面过滤的基础"))
    
    blocks.append(h4("GoodCompanyFactor"))
    blocks.append(txt("选股策略：继承 FinanceBaseFactor，综合财务指标筛选优质公司。具体逻辑在 accumulate 中实现。"))
    blocks.append(bullet("filter_result=True: 符合好公司标准"))
    blocks.append(bullet("适合：价值投资筛选"))
    
    blocks.append(h4("LiveOrDeadFactor（基本面版）"))
    blocks.append(txt("注意：LiveOrDeadFactor 同时存在MACD版本和基本面版本。基本面版本用于判断公司是否处于退市风险边缘。"))
    blocks.append(div())
    
    # ============== 与日线二买对照 ==============
    blocks.append(h2("六、与日线二买的对应"))
    
    blocks.append(h4("① 公式海选 — 缩量回调+形态"))
    blocks.append(txt("可用因子组合："))
    blocks.append(bullet("ZenFactor — 底分型信号(bi_di) + 力度排序(fenxing_power)"))
    blocks.append(bullet("TopBottomFactor — 确认近期高低点位置"))
    blocks.append(bullet("CrossMaVolumeFactor — 均线交叉+量能确认突破"))
    
    blocks.append(h4("② 手工过滤 — 基本面硬指标"))
    blocks.append(txt("可用因子组合："))
    blocks.append(bullet("GoodCompanyFactor — 综合财务质量筛选"))
    blocks.append(bullet("FinanceBaseFactor — 加载具体财务指标"))
    blocks.append(bullet("LiveOrDeadFactor — 排除退市风险"))
    
    blocks.append(h4("③ 板块共振"))
    blocks.append(txt("思路："))
    blocks.append(bullet("Index1dZenFactor — 对板块指数跑缠论"))
    blocks.append(bullet("比较板块指数和个股的底分型时间是否同步"))
    
    blocks.append(h4("④ RPS强度"))
    blocks.append(txt("思路："))
    blocks.append(bullet("无现成因子，需自定义"))
    blocks.append(bullet("计算全市场250日/120日/50日涨幅排名百分比"))
    blocks.append(bullet("叠加到 daily_signals 表中"))
    
    blocks.append(div())
    blocks.append(h3("说明"))
    blocks.append(bullet("filter_result=True 表示该因子产生买入/持仓信号"))
    blocks.append(bullet("继承 TechnicalFactor 的子类可通过 .result_df['filter_result'] 获取信号"))
    blocks.append(bullet("缠论因子需要至少14根K线积累才有计算结果"))
    blocks.append(bullet("基本面因子需要先同步财报数据"))
    
    # Write in batches
    for i in range(0, len(blocks), 30):
        batch = blocks[i:i+30]
        r2 = req("POST", "/open-apis/docx/v1/documents/%s/blocks/%s/children" % (doc_id, doc_id),
                 {"children": batch, "index": -1})
        if r2.get("code") == 0:
            print("  ✅ 批次%d/%d" % (i//30+1, (len(blocks)-1)//30+1))
    
    url = "https://bytedance.feishu.cn/docx/%s" % doc_id
    print("\n✅ 完成!")
    print("  " + url)

if __name__ == "__main__":
    main()
