#!/usr/bin/env python3
"""Format analysis results and upload to Feishu Drive as a text/markdown file."""
import json, os, sys
sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")

from lark_oapi import Client, AccessTokenType
from lark_oapi.core.enum import HttpMethod
from lark_oapi.core.model.base_request import BaseRequest

APP_ID = os.environ.get("FEISHU_APP_ID", "cli_aac502f430f8dbe3")
APP_SECRET = os.environ.get("FEISHU_APP_SECRET", "")

def get_client():
    return Client.builder().app_id(APP_ID).app_secret(APP_SECRET).build()

def request(client, method, uri, paths=None, queries=None, body=None, raw_body=None):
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
    if raw_body is not None: builder = builder.body(raw_body)
    return client.request(builder.build())

def create_docx_file(client, name, folder_token=None):
    """Create a docx file in Feishu Drive (similar to '新建文档')."""
    body = {"name": name}
    if folder_token:
        body["folder_token"] = folder_token
    resp = request(client, "POST", "/open-apis/drive/v1/metas/create", body=body)
    code = getattr(resp, "code", -1)
    raw = getattr(resp, "raw", None)
    data = {}
    if raw and hasattr(raw, "content"):
        try: data = json.loads(raw.content)
        except: pass
    
    if code != 0:
        # Try different approach - create via docx API
        body2 = {"title": name}
        resp2 = request(client, "POST", "/open-apis/docx/v1/documents", body=body2)
        code2 = getattr(resp2, "code", -1)
        raw2 = getattr(resp2, "raw", None)
        data2 = {}
        if raw2 and hasattr(raw2, "content"):
            try: data2 = json.loads(raw2.content)
            except: pass
        if code2 == 0:
            doc = data2.get("data", {}).get("document", {})
            doc_id = doc.get("document_id", "")
            url = f"https://bytedance.feishu.cn/docx/{doc_id}"
            return doc_id, url
        raise Exception(f"Create failed: code={code2} msg={getattr(resp2, 'msg', 'unknown')} data={json.dumps(data2, ensure_ascii=False)[:200]}")
    
    return data.get("data", {}).get("token", ""), ""

def upload_to_drive(client, file_path, file_name, parent_token=None, parent_type="explorer"):
    """Upload a file to Feishu Drive."""
    import requests
    
    # Get tenant access token
    auth_resp = request(client, "POST", "/open-apis/auth/v3/tenant_access_token/internal", 
                        body={"app_id": APP_ID, "app_secret": APP_SECRET})
    raw = getattr(auth_resp, "raw", None)
    token_data = {}
    if raw and hasattr(raw, "content"):
        token_data = json.loads(raw.content)
    access_token = token_data.get("tenant_access_token", "")
    if not access_token:
        raise Exception("Failed to get tenant access token")
    
    # Upload file
    url = "https://open.feishu.cn/open-apis/drive/v1/files/upload_all"
    headers = {"Authorization": f"Bearer {access_token}"}
    
    with open(file_path, "rb") as f:
        file_content = f.read()
    
    # file_name should include extension
    import mimetypes
    mime_type, _ = mimetypes.guess_type(file_name) or "text/plain"
    
    files = {
        "file_name": (None, file_name),
        "parent_type": (None, parent_type or "explorer"),
        "parent_node": (None, parent_token or ""),
        "file": (file_name, file_content, mime_type),
        "size": (None, str(len(file_content))),
    }
    
    resp = requests.post(url, headers=headers, files=files)
    result = resp.json()
    code = result.get("code", -1)
    if code != 0:
        raise Exception(f"Upload failed: code={code} msg={result.get('msg', '')}")
    
    file_token = result.get("data", {}).get("file_token", "")
    return file_token

def main():
    client = get_client()
    
    # Read and parse analysis results
    with open("/home/ubuntu/zvt-home/zen_v3_result.txt", "r") as f:
        lines = f.readlines()
    
    stock_lines = []
    in_stock_section = False
    for line in lines:
        if "力度:" in line:
            in_stock_section = True
            stock_lines.append(line.strip())
    
    # Parse stock data
    parsed = []
    for sl in stock_lines:
        parts = sl.split("|")
        if len(parts) == 2:
            sid = parts[0].strip()
            strength_str = parts[1].replace("力度:", "").strip()
            try:
                strength_val = float(strength_str)
            except:
                strength_val = 0
            parsed.append((sid, strength_val, strength_str))
    
    parsed.sort(key=lambda x: x[1], reverse=True)
    
    # Build markdown content
    md = []
    md.append("# zvt 缠论分析结果 — 2026-07-09\n")
    md.append("## 📊 概览\n")
    md.append("- **分析日期**: 2026-07-09")
    md.append("- **分析范围**: 前100只活跃股")
    md.append("- **方向分布**: 向下 55只 | 向上 43只\n")
    md.append("---\n")
    md.append("## 📈 近期有底分型的个股 (力度排名)\n")
    md.append("| 排名 | 股票代码 | 力度值 |")
    md.append("|------|---------|--------|")
    for i, (sid, _, strength_str) in enumerate(parsed, 1):
        md.append(f"| {i} | {sid} | {strength_str} |")
    
    md.append("\n## 📏 信号统计\n")
    md.append("- **有笔底信号的**: 98只")
    md.append("- **有笔顶信号的**: 96只")
    md.append("\n### 笔信号出现最频繁的个股 (各4次)")
    md.append("- stock_sh_600105")
    md.append("- stock_sh_601899")
    md.append("- stock_sz_002050")
    md.append("- stock_sz_002594")
    md.append("- stock_sz_000725")
    
    md.append("\n---\n")
    md.append(f"*共 {len(parsed)} 只个股出现底分型信号*")
    
    content = "\n".join(md)
    
    # Write to temp file
    output_path = "/tmp/zvt_zen_v3_results.md"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)
    
    print(f"✅ Markdown content written to {output_path}")
    print(f"   {len(parsed)} stocks listed")
    print(f"   {len(content)} chars")
    
    # Try to upload to Feishu Drive
    try:
        print("\n📤 Uploading to Feishu Drive...")
        file_token = upload_to_drive(client, output_path, "zvt缠论分析结果_20260709.md")
        file_url = f"https://bytedance.feishu.cn/drive/{file_token}"
        print(f"✅ Uploaded! File token: {file_token}")
        print(f"   URL: {file_url}")
    except Exception as e:
        print(f"⚠️ Upload failed: {e}")
        print(f"\n📄 文件已保存在本地: {output_path}")
        print(f"   内容片段预览:\n{content[:500]}...")

if __name__ == "__main__":
    main()
