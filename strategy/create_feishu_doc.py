#!/usr/bin/env python3
"""Create a Feishu document with the zvt analysis results."""
import json, os, sys
sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")

from lark_oapi import Client, AccessTokenType
from lark_oapi.core.enum import HttpMethod
from lark_oapi.core.model.base_request import BaseRequest

APP_ID = os.environ.get("FEISHU_APP_ID", "cli_aac502f430f8dbe3")
APP_SECRET = os.environ.get("FEISHU_APP_SECRET", "")

def get_client():
    client = Client.builder().app_id(APP_ID).app_secret(APP_SECRET).build()
    return client

def request(client, method, uri, paths=None, queries=None, body=None):
    http_method = HttpMethod.GET if method == "GET" else HttpMethod.POST
    builder = (
        BaseRequest.builder()
        .http_method(http_method)
        .uri(uri)
        .token_types({AccessTokenType.TENANT})
    )
    if paths: builder = builder.paths(paths)
    if queries: builder = builder.queries(queries)
    if body is not None: builder = builder.body(body)
    return client.request(builder.build())

def create_document(client, title):
    """Create a new Feishu document."""
    body = {"title": title}
    resp = request(client, "POST", "/open-apis/docx/v1/documents", body=body)
    code = getattr(resp, "code", -1)
    if code != 0:
        msg = getattr(resp, "msg", "unknown")
        raise Exception(f"Create doc failed: code={code} msg={msg}")
    data = {}
    raw = getattr(resp, "raw", None)
    if raw and hasattr(raw, "content"):
        data = json.loads(raw.content).get("data", {})
    doc_id = data.get("document", {}).get("document_id", "")
    url = f"https://bytedance.feishu.cn/docx/{doc_id}"
    return doc_id, url

def add_blocks(client, doc_id, block_id, blocks):
    """Add child blocks to a document block."""
    body = {"children": blocks, "index": -1}
    resp = request(
        client, "POST",
        f"/open-apis/docx/v1/documents/{doc_id}/blocks/{block_id}/children",
        body=body,
    )
    code = getattr(resp, "code", -1)
    if code != 0:
        msg = getattr(resp, "msg", "unknown")
        raise Exception(f"Add blocks failed: code={code} msg={msg}")

def make_text(text, bold=False):
    """Create a text element."""
    el = {"text_element": {"text_run": {"content": text}}}
    if bold:
        el["text_element"]["text_run"]["text_element_style"] = {"bold": True}
    return el

def make_text_block(texts):
    """Create a text block with multiple text elements (for inline formatting)."""
    return {"block_type": 2, "text": {"elements": texts, "style": {}}}

def make_heading1(text):
    return {"block_type": 3, "heading1": {"elements": [make_text(text)]}}

def make_heading2(text):
    return {"block_type": 4, "heading2": {"elements": [make_text(text)]}}

def make_heading3(text):
    return {"block_type": 5, "heading3": {"elements": [make_text(text)]}}

def make_divider():
    return {"block_type": 22, "divider": {}}

def make_bullet(text):
    return {"block_type": 12, "bullet": {"elements": [make_text(text)]}}

def make_table(header, rows):
    """Create a table block. Simpler approach: use markdown-style blocks."""
    blocks = []
    # Table header with bold
    hdr_text = " | ".join(header)
    blocks.append(make_text_block([make_text(f"**{hdr_text}**", bold=False)]))
    sep = " | ".join(["---"] * len(header))
    blocks.append(make_text_block([make_text(sep)]))
    for row in rows:
        row_text = " | ".join(str(c) for c in row)
        blocks.append(make_text_block([make_text(row_text)]))
    return blocks

def main():
    client = get_client()
    
    # Create document
    doc_id, url = create_document(client, "zvt缠论分析结果 - 2026-07-09")
    
    # Get the page block id (root of the document)
    # The document root block_id is the same as document_id
    root_block_id = doc_id
    
    # Read analysis results
    with open("/home/ubuntu/zvt-home/zen_v3_result.txt", "r") as f:
        lines = f.readlines()
    
    # Extract stock list with 力度 scores
    stock_lines = []
    summary_lines = []
    in_stock_section = False
    for line in lines:
        if "力度:" in line:
            in_stock_section = True
            stock_lines.append(line.strip())
        elif in_stock_section and "力度:" not in line and "📏" in line:
            summary_lines.append(line.strip())
        elif in_stock_section and "📏" in line:
            summary_lines.append(line.strip())
    
    # Build blocks
    blocks = []
    
    # Title/overview section
    blocks.append(make_heading2("📊 概览"))
    blocks.append(make_text_block([make_text("分析日期: 2026-07-09")]))
    blocks.append(make_text_block([make_text("分析范围: 前100只活跃股")]))
    blocks.append(make_divider())
    
    # Direction distribution
    blocks.append(make_heading2("🔽 方向分布"))
    blocks.append(make_text_block([make_text("向下: 55只 | 向上: 43只")]))
    blocks.append(make_divider())
    
    # Stock list
    blocks.append(make_heading2("📈 近期有底分型的个股 (力度排名)"))
    blocks.append(make_text_block([make_text("stock_id → 力度值 (力度越大, 反弹潜力越强)")]))
    
    # Parse and sort stock data
    parsed = []
    for sl in stock_lines:
        parts = sl.split("|")
        if len(parts) == 2:
            sid = parts[0].strip()
            strength = parts[1].replace("力度:", "").strip()
            try:
                parsed.append((sid, float(strength), strength))
            except:
                parsed.append((sid, 0, strength))
    
    parsed.sort(key=lambda x: x[1], reverse=True)
    
    # Top 20
    blocks.append(make_heading3("🏆 力度 Top 20"))
    for sid, strength_val, strength_str in parsed[:20]:
        blocks.append(make_bullet(f"{sid} → 力度: {strength_str}"))
    
    blocks.append(make_divider())
    
    # Full list
    blocks.append(make_heading3("📋 全部89只底分型个股"))
    for sid, strength_val, strength_str in parsed:
        blocks.append(make_text_block([make_text(f"{sid} | 力度:{strength_str}")]))
    
    blocks.append(make_divider())
    
    # Summary
    blocks.append(make_heading2("📏 信号统计"))
    blocks.append(make_bullet("有笔底信号的: 98只"))
    blocks.append(make_bullet("有笔顶信号的: 96只"))
    
    # Top signal stocks
    blocks.append(make_text_block([make_text("笔信号出现最频繁的个股:")]))
    top_signal = [
        "stock_sh_600105 - 4次",
        "stock_sh_601899 - 4次",
        "stock_sz_002050 - 4次",
        "stock_sz_002594 - 4次",
        "stock_sz_000725 - 4次",
    ]
    for s in top_signal:
        blocks.append(make_bullet(s))
    
    # Send blocks in batches of 50
    batch_size = 50
    for i in range(0, len(blocks), batch_size):
        batch = blocks[i:i+batch_size]
        add_blocks(client, doc_id, root_block_id, batch)
        print(f"  Added blocks {i+1}-{min(i+batch_size, len(blocks))}/{len(blocks)}")
    
    print(f"\n✅ 文档创建成功!")
    print(f"  文档链接: {url}")

if __name__ == "__main__":
    main()
