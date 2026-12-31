"""Black-box tests for the stdio server. All output stays in a disposable folder."""

from pathlib import Path
import json, subprocess, sys, shutil, uuid
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "src/mcp_server.py"


def rpc(method, params=None):
    req = dict(id=1, jsonrpc="2.0", method=method, params=params or {})
    reply = subprocess.run(
        [sys.executable, "-I", "-X", "utf8", str(SERVER)],
        input=json.dumps(req) + "\n",
        text=True,
        encoding="utf8",
        capture_output=True,
        check=True,
        timeout=175,
    )
    return json.loads(reply.stdout)["result"]


def call(name, **args):
    r = rpc("tools/call", dict(name=name, arguments=args))
    if r["isError"]:
        raise RuntimeError(r["content"][0]["text"])
    return r["content"][0]["text"]


def main():
    info = rpc("initialize", dict(protocolVersion="2025-06-18"))
    print(info["serverInfo"])
    tools = rpc("tools/list")["tools"]
    assert len(set(t["name"] for t in tools)) == len(tools) == 35
    for t in tools:
        Draft202012Validator.check_schema(t["inputSchema"])
    assert rpc("tools/call", dict(name="sch_live_edit", arguments={"preview": False}))[
        "isError"
    ]
    assert rpc(
        "tools/call", dict(name="sch_erc", arguments={"path": "relative.kicad_sch"})
    )["isError"]
    from importlib import import_module

    sys.path.insert(0, str(ROOT / "src"))
    for n in ["live_edit", "kipy.symbol", "kipy.footprint", "kipy.board"]:
        import_module(n)
    print("PASS: 35 tools, JSON schemas, validation and imports", flush=True)
    if "--offline" in sys.argv:
        return
    assert call("version").strip().endswith("11.0.0") or "11." in call("version")
    folder = ROOT / ".build" / ("smoke-" + uuid.uuid4().hex)
    shutil.copytree(ROOT / "examples/LDO33", folder)
    try:
        sch = str(folder / "LDO33.kicad_sch")
        pcb = str(folder / "LDO33.kicad_pcb")
        assert json.loads(
            call("kicad_open_window", window="schematic", files=[sch], preview=True)
        )["preview"]
        for tool, path in [
            ("sch_erc", sch),
            ("pcb_drc", pcb),
            ("sch_bom", sch),
            ("sch_pdf", sch),
            ("pcb_gerbers", pcb),
            ("pcb_drill", pcb),
        ]:
            r = call(tool, path=path)
            out = Path(r.splitlines()[0])
            assert out.is_relative_to(folder) and out.exists()
            if out.is_dir():
                assert any(out.iterdir())
            else:
                assert out.stat().st_size
            print(
                tool, [line for line in r.splitlines() if "**" in line][:5], flush=True
            )
        call("lib_file_read", path=str(folder / "Bench.kicad_sym"))
        call("pcb_film_wizard", path=pcb, step="options")
        print("PASS: KiCad CLI, file read, window preview and film options")
    finally:
        shutil.rmtree(folder)
    if "--ipc" in sys.argv:
        print(call("ipc_selftest"))
        subprocess.run(
            [sys.executable, "-I", str(SERVER), "--test-pcb"], check=True, timeout=120
        )


if __name__ == "__main__":
    main()
