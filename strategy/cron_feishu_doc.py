#!/usr/bin/env python3
"""Create Feishu doc with daily 日线二买 signals."""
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

TRADE_DATE = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
TODAY = datetime.now().strftime("%Y-%m-%d")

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
    print("=== 创建飞书文档 ===\n")
    
    # Read data from trade_signals.db with stock names from meta DB
    db = os.path.expanduser("~/zvt-home/trade_signals.db")
    conn = sqlite3.connect(db)
    rows = conn.execute("""
        SELECT stock_code, current_price, strength
        FROM daily_signals 
        WHERE trade_date = ?
        ORDER BY strength DESC
    """, (TRADE_DATE,)).fetchall()
    conn.close()
    
    if not rows:
        print("❌ 无信号数据 (trade_date=%s)" % TRADE_DATE)
        return
    
    print("→ %d 条信号" % len(rows))
    
    # Get names and check history for labels
    mdb = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
    mconn = sqlite3.connect(mdb)
    
    enriched = []
    for code, price, strength in rows:
        r2 = mconn.execute("SELECT name FROM stock WHERE code=?", (code,)).fetchone()
        name = r2[0] if r2 else "未知"
        enriched.append((code, name, price, strength))
    mconn.close()
    
    # Check previous signals for label
    prev_conn = sqlite3.connect(db)
    signals_with_labels = []
    for code, name, price, strength in enriched:
        # Check if appeared before
        prev = prev_conn.execute("""
            SELECT trade_date FROM daily_signals 
            WHERE stock_code=? AND signal_type='日线二买' AND trade_date < ?
            ORDER BY trade_date DESC LIMIT 1
        """, (code, TRADE_DATE)).fetchone()
        
        if prev:
            last_date = prev[0]
            ds = (datetime.strptime(TRADE_DATE, "%Y-%m-%d") - datetime.strptime(last_date, "%Y-%m-%d")).days
            if ds <= 3:
                # Count consecutive days
                streak = 1
                ck = last_date
                while True:
                    p = (datetime.strptime(ck, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
                    ct = prev_conn.execute("""
                        SELECT COUNT(*) FROM daily_signals 
                        WHERE trade_date=? AND stock_code=? AND signal_type='日线二买'
                    """, (p, code)).fetchone()[0]
                    if ct > 0:
                        streak += 1
                        ck = p
                    else:
                        break
                label = "🔁 第%d天" % (streak + 1)
            else:
                label = "⏪ 曾出现"
        else:
            label = "🆕 新出现"
        
        signals_with_labels.append((code, name, price, strength, label))
    prev_conn.close()
    
    # Create document
    print("创建文档...")
    r = req("POST", "/open-apis/docx/v1/documents", {"title": "日线二买信号日报 %s" % TRADE_DATE})
    if r.get("code") != 0:
        print("❌ %s" % r.get("msg", ""))
        return
    doc_id = r.get("data", {}).get("document", {}).get("document_id", "")
    print("✅ doc_id=%s" % doc_id)
    
    # Build blocks
    blocks = []
    blocks.append(heading2("日线二买信号日报"))
    
    blocks.append(text_block(
        "数据日期: %s  |  生成时间: %s  |  扫描: 4356 只" % (TRADE_DATE, TODAY)
    ))
    blocks.append(text_block(
        "筛选漏斗: 底分型初选→短期涨幅过滤→趋势均线→强势基因→力度排序"
    ))
    blocks.append(divider())
    
    # All candidates
    blocks.append(heading3("候选标的 (%d 只)" % len(signals_with_labels)))
    for idx, (code, name, price, strength, label) in enumerate(signals_with_labels, 1):
        blocks.append(bullet(
            " %s %s  |  收盘 %.2f  |  力度 %.4f  |  %s" % (code, name, price, strength, label),
            "#%d " % idx
        ))
    
    blocks.append(divider())
    
    # Stats summary
    blocks.append(heading3("统计概览"))
    new_count = sum(1 for s in signals_with_labels if s[4] == "🆕 新出现")
    repeat_count = sum(1 for s in signals_with_labels if "第" in s[4])
    once_count = sum(1 for s in signals_with_labels if s[4] == "⏪ 曾出现")
    blocks.append(text_block(
        "🆕 新出现: %d  |  🔁 连续: %d  |  ⏪ 曾出现: %d" % (new_count, repeat_count, once_count)
    ))
    
    # Add blocks in batches
    batch_size = 30
    for i in range(0, len(blocks), batch_size):
        batch = blocks[i:i+batch_size]
        r2 = req("POST", "/open-apis/docx/v1/documents/%s/blocks/%s/children" % (doc_id, doc_id),
                 {"children": batch, "index": -1})
        if r2.get("code") == 0:
            print("  ✅ 批次%d/%d" % (i//batch_size + 1, (len(blocks)-1)//batch_size + 1))
        else:
            print("  ⚠️ 批次%d: %s" % (i//batch_size + 1, r2.get("msg", "")))
    
    url = "https://bytedance.feishu.cn/docx/%s" % doc_id
    print("\n✅ 完成!")
    print("  " + url)
    
    # Also output the URL for this cron report
    print("\n---飞书文档链接---")
    print(url)

if __name__ == "__main__":
    main()
