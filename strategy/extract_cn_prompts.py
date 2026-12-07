"""从 TradingAgents-CN 社区仓的种子服务里导出内置智能体默认提示词。"""

import ast
import json
import re
from pathlib import Path

SRC = Path("/home/ubuntu/trading-agents-cn/app/services/system_prompt_seed_service.py")
OUT = Path("/home/ubuntu/quant-agent-lab/docs/tradingagents/prompts-community.md")

text = SRC.read_text(encoding="utf-8")
# 截取 _build_system_prompt_templates 的 return [ ... ] 列表
start = text.index("return [")
end = text.index("\n    ]", start)
block = "return [\n" + text[start + len("return ["):end + len("\n    ]")]

# 用 ast 解析比正则稳（字符串里有中文引号、换行）
tree = ast.parse("def _f():\n    " + block.replace("\n", "\n    ").lstrip())
ret = [n for n in ast.walk(tree) if isinstance(n, ast.Return)][0]
items = ast.literal_eval(ret.value)

lines = ["# TradingAgents-CN 社区版内置提示词（源码导出）", ""]
lines.append(f"来源：`app/services/system_prompt_seed_service.py`（commit 7f7afac，community v3.0.3），共 {len(items)} 条。")
lines.append("")
lines.append("> 注意：这是社区版种子模板。本机部署的 Pro 版提示词是另一套（合规强化：禁止买卖建议、证据分层、JSON 收尾），")
lines.append("> 以 `prompts.md`（日志还原）为准，两者不要混用。")
lines.append("")

for it in items:
    name = it.get("agent_name") or it.get("agent_type") or "unknown"
    content = it.get("content") or {}
    sp = content.get("system_prompt") or ""
    lines.append(f"## {name}（{it.get('template_name', '')}）")
    lines.append("")
    lines.append("```text")
    lines.append(sp.strip())
    lines.append("```")
    lines.append("")

OUT.write_text("\n".join(lines), encoding="utf-8")
print(json.dumps({"templates": len(items), "names": [i.get("agent_name") for i in items]}, ensure_ascii=False))
