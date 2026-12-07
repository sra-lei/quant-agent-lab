"""从 TradingAgents 运行日志里还原智能体提示词、工作流拓扑与实际执行顺序。"""

import json
import re
from pathlib import Path

LOG = Path("/home/ubuntu/trading-agents-v2/logs/tradingagents.log")
OUT = Path("/home/ubuntu/quant-agent-lab/docs/tradingagents")
TS = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \|")
PROMPT = re.compile(r"提示词: (.*)$")
NODE_START = re.compile(r"🚀 ([a-z_]+) \(([^)]+)\) - 开始执行")


def extract_prompts() -> dict[str, str]:
    lines = LOG.read_text(encoding="utf-8", errors="ignore").splitlines()
    found: dict[str, str] = {}
    i = 0
    while i < len(lines):
        m = PROMPT.search(lines[i])
        if not m:
            i += 1
            continue
        block = [m.group(1)]
        j = i + 1
        while j < len(lines) and not TS.match(lines[j]):
            block.append(lines[j])
            j += 1
        text = "\n".join(block).strip()
        key = text.split("\n")[0][:40]
        if len(text) > 80 and key not in found:
            found[key] = text
        i = j
    return found


def extract_workflow() -> dict:
    text = LOG.read_text(encoding="utf-8", errors="ignore")
    nodes = json.loads(re.search(r"节点列表: (\[.*?\])", text).group(1).replace("'", '"'))
    raw_edges = json.loads(re.search(r"边列表: (\[.*?\])", text).group(1).replace("'", '"'))

    labels = {}
    for nid, label in re.findall(r"🚀 ([a-z_]+) \(([^)]+)\)", text):
        labels[nid] = label

    edges = []
    for e in raw_edges:
        head, tail = e.split(":", 1)
        src, dst = tail.split("->")
        edges.append({"id": head, "from": src, "to": dst})

    seq = []
    for _, nid, label in re.findall(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^\n]*🚀 ([a-z_]+) \(([^)]+)\) - 开始执行", text):
        if not seq or seq[-1]["node"] != nid:
            seq.append({"node": nid, "label": label})

    return {
        "name": "default_analysis",
        "source": "system_preset",
        "nodes": [{"id": n, "label": labels.get(n, "")} for n in nodes],
        "edges": edges,
        "observed_sequence": seq,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    prompts = extract_prompts()
    wf = extract_workflow()
    (OUT / "workflow.json").write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")

    md = ["# TradingAgents 的智能体提示词（从运行日志还原）", ""]
    md.append(f"共还原 **{len(prompts)}** 段提示词，来源：`tradingagents.log` 的 `[模板渲染] 提示词` 记录。")
    md.append("")
    for k, v in prompts.items():
        md.append(f"## {k}")
        md.append("")
        md.append("```text")
        md.append(v)
        md.append("```")
        md.append("")
    (OUT / "prompts.md").write_text("\n".join(md), encoding="utf-8")

    print(json.dumps({"prompts": len(prompts), "nodes": len(wf["nodes"]),
                      "edges": len(wf["edges"]), "sequence": len(wf["observed_sequence"])},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
