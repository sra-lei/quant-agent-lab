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
    return Client.builder().app_id(APP_ID).app_secret(APP_SECRET).build()

def do_request(client, method, uri, paths=None, body=None):
    http_method = HttpMethod.GET if method == "GET" else HttpMethod.POST
    builder = (
        BaseRequest.builder()
        .http_method(http_method)
        .uri(uri)
        .token_types({AccessTokenType.TENANT})
    )
    if paths: builder = builder.paths(paths)
    if body is not None: builder = builder.body(body)
    return client.request(builder.build())

def create_doc(client, title):
    resp = do_request(client, "POST", "/open-apis/docx/v1/documents", body={"title": title})
    raw = getattr(resp, "raw", None)
    data = {}
    if raw and hasattr(raw, "content"):
        data = json.loads(raw.content)
    doc = data.get("data", {}).get("document", {})
    doc_id = doc.get("document_id", "")
    url = f"https://bytedance.feishu.cn/docx/{doc_id}"
    print(f"  doc_id={doc_id}")
    return doc_id, url

def add_blocks(client, doc_id, page_block_id, blocks):
    """Add blocks as children of page_block_id."""
    body = {"children": blocks, "index": -1}
    resp = do_request(
        client, "POST",
        f"/open-apis/docx/v1/documents/{doc_id}/blocks/{page_block_id}/children",
        body=body,
    )
    raw = getattr(resp, "raw", None)
    data = {}
    if raw and hasattr(raw, "content"):
        data = json.loads(raw.content)
    code = data.get("code", getattr(resp, "code", -1))
    if code != 0:
        msg = data.get("msg", "")
        print(f"  ⚠️ add_blocks({len(blocks)} blocks): code={code} msg={msg}")
        return False
    return True

def text_elem(content, bold=False):
    style = {"bold": True} if bold else {}
    return {"text_run": {"content": content, "text_element_style": style}}

def text_block(elements):
    return {"block_type": 2, "text": {"elements": elements, "style": {}}}

def heading1(text):
    return {"block_type": 3, "heading1": {"elements": [{"text_run": {"content": text}}], "style": {}}}

def heading2(text):
    return {"block_type": 4, "heading2": {"elements": [{"text_run": {"content": text}}], "style": {}}}

def heading3(text):
    return {"block_type": 5, "heading3": {"elements": [{"text_run": {"content": text}}], "style": {}}}

def bullet(text, bold_prefix=None):
    elements = []
    if bold_prefix:
        elements.append(text_elem(bold_prefix, bold=True))
        elements.append(text_elem(text))
    else:
        elements.append(text_elem(text))
    return {"block_type": 12, "bullet": {"elements": elements}}

def divider():
    return {"block_type": 22, "divider": {}}

def ordered(text):
    return {"block_type": 13, "ordered": {"elements": [{"text_run": {"content": text}}]}}

def table_cell(elements):
    return {"text": {"elements": elements, "style": {}}}

def make_table(headers, rows):
    """Create a table block (Feishu block_type 31)."""
    header_cells = [[table_cell([text_elem(h, bold=True)])] for h in headers]
    data_cells = [[table_cell([text_elem(str(c))]) for c in row] for row in rows]
    all_rows = [header_cells] + data_cells
    property = {"column_size": len(headers), "column_width": [120]*len(headers)}
    return {"block_type": 31, "table": {"property": property, "cells": all_rows}}

def main():
    client = get_client()
    
    # Read and parse stock data
    with open("/home/ubuntu/zvt-home/zen_v3_result.txt", "r") as f:
        lines = f.readlines()
    
    stock_lines = [l.strip() for l in lines if "力度:" in l]
    parsed = []
    for sl in stock_lines:
        parts = sl.split("|")
        if len(parts) == 2:
            sid = parts[0].strip()
            s = parts[1].replace("力度:", "").strip()
            try: v = float(s)
            except: v = 0
            parsed.append((sid, v, s))
    parsed.sort(key=lambda x: x[1], reverse=True)
    
    # Create document
    print("📄 Creating document...")
    doc_id, url = create_doc(client, "zvt缠论分析结果 - 2026-07-09")
    
    # Build blocks in one batch
    blocks = []
    
    blocks.append(heading2("📊 概览"))
    blocks.append(bullet("2026-07-09", "分析日期: "))
    blocks.append(bullet("前100只活跃股", "分析范围: "))
    blocks.append(bullet("向下 55只 | 向上 43只", "方向分布: "))
    blocks.append(bullet("0只", "有中枢(二买候选): "))
    blocks.append(bullet("89只", "近期有底分型: "))
    blocks.append(bullet("98只 | 有笔顶: 96只", "笔信号: "))
    blocks.append(divider())
    
    blocks.append(heading2("🏆 底分型力度 Top 20"))
    blocks.append(text_block([text_elem("代码", bold=True), text_elem("  |  力度")]))
    for i, (sid, _, s) in enumerate(parsed[:20], 1):
        code = sid.replace("stock_sh_", "sh.").replace("stock_sz_", "sz.")
        blocks.append(ordered(f"{code}  →  力度:{s}"))
    
    blocks.append(divider())
    blocks.append(heading2(f"📋 全部{len(parsed)}只底分型个股"))
    blocks.append(text_block([text_elem("排名", bold=True), text_elem("  |  "), text_elem("代码", bold=True), text_elem("  |  "), text_elem("力度", bold=True)]))
    for i, (sid, _, s) in enumerate(parsed, 1):
        code = sid.replace("stock_sh_", "sh.").replace("stock_sz_", "sz.")
        blocks.append(ordered(f"{code}  |  {s}"))
    
    blocks.append(divider())
    blocks.append(heading2("📏 笔信号最频繁个股 (各4次)"))
    for s in ["600105", "601899", "002050", "002594", "000725"]:
        blocks.append(bullet(s))
    
    # Send in batches of 30
    print(f"  Adding {len(blocks)} blocks...")
    batch_size = 30
    for i in range(0, len(blocks), batch_size):
        batch = blocks[i:i+batch_size]
        ok = add_blocks(client, doc_id, doc_id, batch)
        if ok:
            print(f"  ✅ blocks {i+1}-{min(i+batch_size, len(blocks))}/{len(blocks)}")
        else:
            print(f"  ❌ failed at batch {i+1}")
            break
    
    print(f"\n✅ 文档创建成功!")
    print(f"  链接: {url}")

if __name__ == "__main__":
    main()
