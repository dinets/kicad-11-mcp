from pathlib import Path
import json, subprocess, sys
root=Path(__file__).resolve().parents[1]
request={"jsonrpc":"2.0","id":1,"method":"tools/list"}
raw=subprocess.check_output([sys.executable,"-I",str(root/"src/mcp_server.py")],input=(json.dumps(request)+"\n").encode())
tools=json.loads(raw)["result"]["tools"]
lines=["# MCP tool reference", "", "Generated from the server with `python scripts/reference.py`. Required inputs are marked with an asterisk. Use the JSON schemas for nested operations and enum values.", "", "[Full input schemas](tools.json) · [Workflow and limits](usage.md)", ""]
for t in sorted(tools,key=lambda t:t["name"]):
    schema=t["inputSchema"]
    args=", ".join("`"+key+"`"+(" **∗**" if key in schema["required"] else "") for key in schema["properties"])
    lines.extend(["## "+t["name"], "", t["description"], "", "Inputs — "+(args or "none"), ""])
(root/"docs/tools.md").write_text("\n".join(lines),encoding="utf8")
(root/"docs/tools.json").write_text(json.dumps(tools,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
