# Validation record

Windows x64, CPython 3.13.2, KiCad 11.0.0 RC1. The following checks were made on the portable repository, separately from the previous local Codex installation.

| Check | Result |
| --- | --- |
| Clean folder containing a space, isolated environment | Passed with a local wheel cache downloaded from PyPI. The installation fetched the protocol archive from GitLab and verified its digest. |
| Dependency integrity | 15 pinned wheel hashes and pip check passed. |
| Initialization and tool list | 35 unique tools, schemas and client imports passed. Invalid arguments rejected. |
| LDO33 example | ERC reported 0 errors and 0 warnings. DRC reported 0 violations and 0 unconnected pads. |
| Saved files | BOM, PDF, Gerber and drill output created. Library read, film options and application launch preview passed. |
| Live integration | The original local schematic self-test passed all eight operations. In the isolated build session the portable schematic and board processes could not connect to the named pipe (Permission denied). Retest on the intended Windows desktop. |
| CI | The workflow is provided for Windows. No hosted run has been verified. |

## Reproduce

After installation, run in PowerShell from the project root.

```powershell
.\.venv\Scripts\python.exe -I tests\smoke.py --offline
.\.venv\Scripts\python.exe -I tests\smoke.py
.\.venv\Scripts\python.exe -I tests\smoke.py --ipc
```

The offline check validates imports and protocol schemas. The CLI test prints ERC and DRC counts for review. The IPC option adds temporary projects for schematic and board editing. Expected schematic operations are wire, junction, label, place, move, set, save and delete. The board test checks a move with attached track, pitch preview, application and save. A failed schematic test stops the combined run. To test the PCB independently run the environment's Python with `-I src/mcp_server.py --test-pcb`.

For an end-to-end desktop check, connect Codex to this checkout, open a **copy** of the sample and verify status, read, preview, apply, undo, save and reopen. Confirm the active file path before editing. Do not infer hardware readiness from these software tests.

For a pre-downloaded wheel cache set KICAD_MCP_WHEELHOUSE to its absolute directory before installation. The ordinary online pip download path still needs validation on a second machine.
