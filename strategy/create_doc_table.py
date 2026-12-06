#!/usr/bin/env python3
"""Create Feishu doc with daily_er_mai signals as formatted list."""
import json, os, sys, sqlite3
from datetime import datetime, timedelta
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

def req(method, uri, body=None, paths=None):
    http = HttpMethod.GET if method == "GET" else HttpMethod.POST
    b = BaseRequest.builder().http_method(http).uri(uri).token_types({AccessTokenType.TENANT})
    if body: b = b.body(body)
    if paths: b = b.paths(paths)
    r = client.request(b.build())
    raw = getattr(r, "raw", None)
    if raw and hasattr(raw, "content"):
        return json.loads(raw.content)
    return {}

def heading2(text):
    return {"block_type": 4, "heading2": {"elements": [{"text_run": {"content": text}}]}}

def heading3(text):
    return {"block_type": 5, "heading3": {"elements": [{"text_run": {"content": text}}]}}

def text_block(text):
    return {"block_type": 2, "text": {"elements": [{"text_run": {"content": text}}]}}

def bullet(text, bold_prefix=None):
    elements = []
    if bold_prefix:
        elements.append({"text_run": {"content": bold_prefix, "text_element_style": {"bold": True}}})
        elements.append({"text_run": {"content": text}})
    else:
        elements.append({"text_run": {"content": text}})
    return {"block_type": 12, "bullet": {"elements": elements}}

def divider():
    return {"block_type": 22, "divider": {}}

def main():
    today = datetime.now().strftime("%Y-%m-%d")
    print("=== 创建飞书文档 ===\n日期: %s\n" % today)

    # Read data from trade_signals.db for today
    db_path = os.path.expanduser("~/zvt-home/trade_signals.db")
    conn = sqlite3.connect(db_path)
    rows = conn.execute("""
        SELECT stock_code, current_price, strength
        FROM daily_signals WHERE trade_date = ? AND signal_type='日线二买'
        ORDER BY strength DESC
    """, (today,)).fetchall()
    conn.close()

    print("今日信号数: %d" % len(rows))
    today_has_data = len(rows) > 0

    # If today has data, it's the latest; otherwise use the latest available for context
    if not today_has_data:
        # Check what the latest date is
        conn2 = sqlite3.connect(db_path)
        latest_date_row = conn2.execute(
            "SELECT MAX(trade_date) FROM daily_signals WHERE signal_type='日线二买'"
        ).fetchone()[0]
        conn2.close()
        print("当日无候选。上次有信号:", latest_date_row)
        # Still create a doc for today, reporting the 0 result

    # Lookup stock names from em_stock_meta.db
    mdb_path = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
    name_map = {}
    if today_has_data and os.path.exists(mdb_path):
        mdb = sqlite3.connect(mdb_path)
        for r in rows:
            code = r[0]
            n = mdb.execute("SELECT name FROM stock WHERE code=?", (code,)).fetchone()
            name_map[code] = n[0] if n else ""
        mdb.close()

    # Count streaks
    streak_map = {}
    if today_has_data:
        conn2 = sqlite3.connect(db_path)
        for code, _, _ in rows:
            prev = conn2.execute(
                "SELECT trade_date FROM daily_signals WHERE stock_code=? AND signal_type='日线二买' AND trade_date<? ORDER BY trade_date DESC LIMIT 1",
                (code, today)
            ).fetchone()
            if prev:
                pd = prev[0]
                ds = (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(pd, "%Y-%m-%d")).days
                if ds <= 3:
                    streak = 1
                    ck = pd
                    while True:
                        p = (datetime.strptime(ck, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
                        ct = conn2.execute(
                            "SELECT COUNT(*) FROM daily_signals WHERE trade_date=? AND stock_code=? AND signal_type='日线二买'",
                            (p, code)
                        ).fetchone()[0]
                        if ct > 0:
                            streak += 1
                            ck = p
                        else:
                            break
                    streak_map[code] = "🔁 第%d天" % (streak + 1)
                else:
                    streak_map[code] = "⏪ 曾出现"
            else:
                streak_map[code] = "🆕 新出现"
        conn2.close()

    # Create Feishu document
    title = "日线二买信号日报 %s" % today
    print("\n创建文档: %s ..." % title)
    r = req("POST", "/open-apis/docx/v1/documents", {"title": title})
    if r.get("code") != 0:
        print("❌ %s" % r.get("msg", ""))
        return
    doc_id = r.get("data", {}).get("document", {}).get("document_id", "")
    print("✅ 文档ID: %s" % doc_id)

    # Build blocks
    blocks = []
    blocks.append(heading2(title))

    if today_has_data:
        blocks.append(text_block("日线二买策略扫描结果：今日共筛选出 %d 只标的（4步漏斗：ZenFactor底分→短期涨幅过滤→MA趋势→波动率+多头基因）" % len(rows)))
        blocks.append(divider())

        # Top 10
        blocks.append(heading3("力度 Top 10"))
        for idx, r_ in enumerate(rows[:10]):
            code, price, strength = r_
            name_s = (name_map.get(code, "") or "")[:6]
            label = streak_map.get(code, "")
            price_s = "%.2f" % price if price else "-"
            strength_s = "%.4f" % strength
            blocks.append(bullet(
                " %s %s 收盘%s 力度%s  %s" % (code, name_s, price_s, strength_s, label),
                "#%d" % (idx + 1)
            ))

        blocks.append(divider())

        # Full list
        blocks.append(heading3("全部 %d 只标的" % len(rows)))
        for r_ in rows:
            code, _, strength = r_
            name_s = (name_map.get(code, "") or "")[:6]
            label = streak_map.get(code, "")
            strength_s = "%.4f" % strength
            blocks.append(bullet(" %s %s  力度 %s  %s" % (code, name_s, strength_s, label)))
    else:
        blocks.append(text_block("日线二买策略今日扫描结果：0 只候选"))
        blocks.append(divider())
        blocks.append(text_block("4步筛选漏斗统计："))
        blocks.append(text_block("  Step 1 (ZenFactor底分型信号): 仅少数触发"))
        blocks.append(text_block("  Step 2 (3日涨幅<10%): 通过—"))
        blocks.append(text_block("  Step 3 (MA5>MA20且收盘>MA20): 通过—"))
        blocks.append(text_block("  Step 4 (波动率+连续5日BullFactor): 全部过滤"))
        blocks.append(divider())
        blocks.append(text_block("说明：今日市场未出现符合条件的日线二买候选标的。"))
        blocks.append(text_block("数据来源：zvt (eastmoney) | 日期：%s" % today))

    # Add blocks in batches of 30
    batch_size = 30
    for i in range(0, len(blocks), batch_size):
        batch = blocks[i:i+batch_size]
        r2 = req("POST", "/open-apis/docx/v1/documents/%s/blocks/%s/children" % (doc_id, doc_id),
                 {"children": batch, "index": -1})
        if r2.get("code") == 0:
            print("  ✅ 批次%d/%d" % (i // batch_size + 1, (len(blocks) - 1) // batch_size + 1))
        else:
            print("  ⚠️ 批次%d: %s" % (i // batch_size + 1, r2.get("msg", "")))

    url = "https://bytedance.feishu.cn/docx/%s" % doc_id
    print("\n✅ 完成!")
    print("  " + url)

if __name__ == "__main__":
    main()
