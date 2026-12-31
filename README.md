# KiCad 11 MCP

A local Windows stdio server for working with KiCad 11 from Codex or another MCP client. Inspect the open schematic, preview changes to a board, edit a symbol or footprint, and export manufacturing files. Includes a [small regulator project](examples/LDO33) for practice.

**Release candidate for testing** · 35 MCP tools · Windows x64 · CPython 3.13 x64 · KiCad 11.0.0 RC1

[Українська інструкція](docs/uk.md) · [Workflow](docs/usage.md) · [All tools](docs/tools.md) · [Test report](docs/testing.md) · [Dependencies and rights](NOTICE.md)

## What you can do

| Task | Tools to start with |
| --- | --- |
| Inspect an open sheet and preview a group of changes | `ipc_status`, `sch_live_read`, `sch_live_edit` |
| Inspect a board, move a footprint or change pad pitch | `pcb_live_status`, `pcb_live_read`, `pcb_live_pitch` |
| Find a part, inspect a library or edit its working copy | `lib_search`, `lib_definition`, `lib_editor_read` |
| Check saved designs and produce files | `sch_erc`, `pcb_drc`, `sch_pdf`, `sch_bom`, `pcb_gerbers`, `pcb_drill` |
| Prepare a film proof for a selected layer | `pcb_film_wizard` |

## Install on Windows

1. Install [Python 3.13 x64](https://www.python.org/downloads/windows/) with pip and the Python launcher. Install [KiCad 11](https://www.kicad.org/download/windows/) separately. The protocol bindings target [11.0.0 RC1](https://www.kicad.org/blog/2026/12/KiCad-Version-11.0.0-Release-Candidate-1-Available/). Later versions need verification.
2. Extract the ZIP or clone the repository into a writable folder. Keep it there after installation. Use a regular Windows account. Internet access to PyPI, its file host and GitLab is required for the first setup.
3. Run **Install.cmd** or use PowerShell in the extracted folder.

```powershell
py -3.13 -I install.py
```

If your KiCad folder is different, set `$env:KICAD_CLI` to the absolute path of `kicad-cli.exe` in PowerShell before running the Python command. The default is `C:\Program Files\KiCad\11.0\bin\kicad-cli.exe`.

4. Review the generated **codex.local.toml**. Merge its KiCad sections into `%USERPROFILE%\.codex\config.toml`. Back up the original first. Replace any previous sections with the same names and preserve all unrelated settings. The installer never changes your Codex configuration.
5. Enable the IPC API in KiCad preferences. Restart KiCad after changing this setting, then open a project and its schematic. Restart Codex to load the server. Start with “Use ipc_status to list open schematics without changing anything.”

The installer creates `.venv`, `.bindings` and `.build` inside this checkout. It uses the base Python's pip to install hash-locked wheels into the virtual environment and checks the protocol source digest before generating bindings. Do not commit those folders or the generated local TOML.

## Verify before editing

```powershell
.\.venv\Scripts\python.exe -I tests\smoke.py
.\.venv\Scripts\python.exe -I tests\smoke.py --ipc
```

The first test uses a disposable copy of the example. The second adds temporary headless schematic and PCB tests. Run them in a regular Windows session with local IPC access. Read the [verification report](docs/testing.md) for the scope of testing.

**Use trusted projects and clients only.** This server can write files, open programs and change unsaved designs. Preview edits, re-read changes and ask before saving. A save includes manual changes. See [security notes](SECURITY.md).

## Update or uninstall

Back up projects before an update. Install in a new folder and run the checks before switching the Codex entry. To uninstall, remove only this server's configuration sections, restart Codex and remove the checkout after moving any projects or exports you want to keep. KiCad and system Python are separate installations.

## Distribution

The server reports version 1.6.0. This repository packages the working scripts for portable installation. Read [NOTICE.md](NOTICE.md) before redistribution.
