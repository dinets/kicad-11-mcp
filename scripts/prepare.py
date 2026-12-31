"""Build the KiCad 11 RC1 bindings from verified upstream protocol definitions."""

import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
URL = "https://gitlab.com/kicad/code/kicad/-/archive/11.0.0-rc1/kicad-11.0.0-rc1.zip?path=api/proto"
DIGEST = "2830e3750dca374928b641606f5f22d7e95a4819d1e7b9510528545839aebc52"


def build():
    import grpc_tools
    from grpc_tools import protoc

    cache = ROOT / ".build"
    cache.mkdir(exist_ok=True)
    archive = cache / "protocol.zip"
    if not archive.exists():
        with urllib.request.urlopen(URL, timeout=90) as response:
            data = response.read(3000000)
    else:
        data = archive.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = [
            (n.split("/api/proto/")[-1], z.read(n))
            for n in sorted(z.namelist())
            if n.endswith(".proto")
        ]
    digest = hashlib.sha256(b"".join(n.encode() + b"\0" + b for n, b in files))
    if digest.hexdigest() != DIGEST:
        raise RuntimeError(
            "Unexpected KiCad definitions. Check .build/protocol.zip and the upstream tag."
        )
    archive.write_bytes(data)
    src = cache / "proto"
    paths = []
    for name, content in files:
        path = src / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        paths.append(str(path))
    dest = ROOT / ".bindings" / "kipy"
    shutil.copytree(ROOT / "vendor" / "kipy", dest, dirs_exist_ok=True)
    out = dest / "proto"
    std = Path(grpc_tools.__file__).parent / "_proto"
    if protoc.main(["protoc", f"-I{src}", f"-I{std}", f"--python_out={out}", *paths]):
        raise RuntimeError("protoc failed")
    for f in out.rglob("*_pb2.py"):
        text = re.sub(
            r"^from (board|common|schematic)([. ])",
            r"from kipy.proto.\1\2",
            f.read_text(encoding="utf8"),
            flags=re.M,
        )
        f.write_text(text, encoding="utf8")
    sys.path.insert(0, str(ROOT / "src"))
    import check_ipc, live_edit, kipy.symbol, kipy.footprint, kipy.board

    print("KiCad IPC bindings ready.")


def config():
    exe = Path(
        os.environ.get(
            "KICAD_CLI",
            str(
                Path(os.environ.get("ProgramFiles", "C:/Program Files"))
                / "KiCad/11.0/bin/kicad-cli.exe"
            ),
        )
    )
    if not exe.is_absolute() or not exe.is_file():
        raise SystemExit(
            "KiCad 11 not found. Set KICAD_CLI to the absolute path of kicad-cli.exe."
        )
    result = subprocess.run(
        [exe, "version"], capture_output=True, timeout=30, check=True
    )
    version = result.stdout.decode(errors="replace").strip().splitlines()[-1]
    if not version.startswith("11."):
        raise SystemExit(f"Expected KiCad 11, got {version}")
    lines = [
        "[mcp_servers.kicad]",
        "command = " + json.dumps(sys.executable, ensure_ascii=False),
        "args = "
        + json.dumps(
            ["-I", "-X", "utf8", str(ROOT / "src" / "mcp_server.py")],
            ensure_ascii=False,
        ),
        "tool_timeout_sec = 180",
        "[mcp_servers.kicad.env]",
        "KICAD_CLI = " + json.dumps(str(exe), ensure_ascii=False),
    ]
    (ROOT / "codex.local.toml").write_text("\n".join(lines) + "\n", encoding="utf8")
    print("Detected KiCad", version, "- local config written to codex.local.toml")


if __name__ == "__main__":
    build()
    if "--bindings-only" not in sys.argv:
        config()
