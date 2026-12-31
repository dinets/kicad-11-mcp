"""User-local installation. No changes to KiCad, registry or Codex settings."""

import os
import sys
import subprocess
from pathlib import Path
import venv
import platform

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
if (
    sys.platform != "win32"
    or platform.machine().upper() != "AMD64"
    or sys.version_info[:2] != (3, 13)
    or sys.maxsize < 2**32
):
    sys.exit("Use CPython 3.13 x64 on Windows (py -3.13 install.py).")


def run(*cmd):
    subprocess.run(cmd, check=True)


dest = ROOT / ".venv"
if not dest.exists():
    venv.create(dest, with_pip=False)
py = dest / "Scripts" / "python.exe"
run(
    py,
    "-I",
    "-c",
    "import sys; assert sys.version_info[:2]==(3,13) and sys.prefix!=sys.base_prefix",
)
wheels = os.environ.get("KICAD_MCP_WHEELHOUSE")
source = (
    ["--no-index", "--find-links", wheels]
    if wheels
    else ["--index-url", "https://pypi.org/simple"]
)
run(
    sys.executable,
    "-I",
    "-m",
    "pip",
    "--python",
    py,
    "install",
    "--disable-pip-version-check",
    "--only-binary=:all:",
    "--require-hashes",
    *source,
    "-r",
    "requirements.txt",
)
run(sys.executable, "-I", "-m", "pip", "--python", py, "check")
ci = "--bindings-only" in sys.argv
run(py, "-I", "scripts/prepare.py", *(["--bindings-only"] if ci else []))
run(py, "-I", "tests/smoke.py", "--offline")
if not ci:
    print("Ready. Merge codex.local.toml into your Codex config, then restart Codex.")
