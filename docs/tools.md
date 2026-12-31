# MCP tool reference

Generated from the server with `python scripts/reference.py`. Required inputs are marked with an asterisk. Use the JSON schemas for nested operations and enum values.

[Full input schemas](tools.json) · [Workflow and limits](usage.md)

## ipc_selftest

Test KiCad 11 editing on a temporary schematic in a dedicated headless process. Never touches the current project.

Inputs — none

## ipc_status

Read live KiCad IPC version and list open schematic sheets, project names and paths. No edits.

Inputs — none

## kicad_open_window

Open a visible installed KiCad application, optionally with existing local files. GerbView accepts Gerber and drill files, not SVG/PDF. Use files=[] for an empty window. Avoid duplicates for already open projects, PCBs or sheets. preview=true validates without launching.

Inputs — `window` **∗**, `files`, `preview`

## lib_definition

Read a library symbol or footprint definition by exact nickname and name without editing. Native KiCad protobuf JSON in chunks, lengths in nm.

Inputs — `kind` **∗**, `library` **∗**, `name` **∗**, `offset`

## lib_editor_edit

Live symbol and footprint item edits. Use latest read and preview first. Applies one undo group, no save. Absolute [x,y] mm. pin requires at, number, name, optional direction RIGHT/LEFT/UP/DOWN, electrical PASSIVE/INPUT/OUTPUT/POWER_INPUT etc, length and shape. pad requires at, number, size [w,h], style smd or pth with drill, shape CIRCLE/RECTANGLE/OVAL. label: text and at. line: footprint start,end,width,layer. graphic and field: symbol patch_json. change, duplicate or delete use id. patch_json merges native fields from detail read, arrays replaced, nm. Use save separately. Verify readback.

Inputs — `kind` **∗**, `library` **∗**, `name` **∗**, `revision` **∗**, `operations` **∗**, `preview`

## lib_editor_open

Open KiCad Symbol or Footprint Editor via KiCad IPC tool action in a running KiCad project. For footprint only, optional library and name load an item into an already opened editor. Never overwrites pending changes.

Inputs — `kind` **∗**, `library`, `name`

## lib_editor_read

Read active editor including unsaved item IDs, types, coordinates in mm and fresh revision. Set detail=true for native protobuf JSON (nanometers) or filter by id. Offset pages of 40.

Inputs — `kind` **∗**, `library` **∗**, `name` **∗**, `detail`, `id`, `offset`

## lib_editor_save

Explicitly save current library editor changes. Use copy_to=Library:Name for a new copy without overwrite. Requires confirm=true.

Inputs — `kind` **∗**, `library` **∗**, `name` **∗**, `revision` **∗**, `copy_to`, `confirm` **∗**

## lib_editor_select

Select current editor items by UUID. Empty array clears selection.

Inputs — `kind` **∗**, `library` **∗**, `name` **∗**, `revision` **∗**, `ids` **∗**

## lib_editor_status

List active Symbol and Footprint Editor documents with exact library nickname and name, modified flag and errors per editor.

Inputs — none

## lib_file_read

Read saved .kicad_sym or .pretty directory by absolute local path. List items or provide name for exact native S-expression. Revision and offset for paging. No unsaved data.

Inputs — `path` **∗**, `name`, `offset`

## lib_file_svg

Render an existing named symbol or footprint from a saved library to an SVG proof folder. Path to .kicad_sym or .pretty.

Inputs — `path` **∗**, `name` **∗**

## lib_file_write

Create or replace a single named item in a project library, including a new .pretty or .kicad_sym. Use complete native (symbol ...) or (footprint ...) S-expression and revision from read, or NEW for a new library. Preview validates via KiCad SVG and is default. Close this library in editors before commit, preview=false applies atomically with backup. No library table changes.

Inputs — `path` **∗**, `name` **∗**, `revision` **∗**, `definition` **∗**, `preview`

## lib_search

Search loaded KiCad symbols or footprints, optional library nickname. Returns up to 80 matches from offset.

Inputs — `kind` **∗**, `library`, `query`, `offset`

## pcb_drc

Check PCB design rules. Writes to a new folder next to input.

Inputs — `path` **∗**

## pcb_drill

Export drill files. Writes to a new folder next to input.

Inputs — `path` **∗**

## pcb_film

Export saved local .kicad_pcb as 1:1 monochrome film in a new folder. One file per selected layer, optional outline. Default B.Cu positive, no mirror. Drill 0 none, 1 small, 2 actual. Choose polarity and mirror explicitly for process.

Inputs — `path` **∗**, `layers`, `format`, `mirror`, `negative`, `outline`, `drill`

## pcb_film_wizard

Film Wizard for PCB phototools. options lists settings. Use preview for actual 1:1 SVG proofs, then export for PDF/SVG and recipe. Default source live requires revision from pcb_live_read, includes unsaved edits. Saved uses file on disk. Confirm which side faces resist and polarity with user. One film per layer. Mirror front/back independently. No PCB save.

Inputs — `path` **∗**, `revision`, `source`, `step` **∗**, `preset`, `layers`, `mirror`, `polarity`, `holes`, `outline`, `format`

## pcb_gerbers

Export Gerber files. Writes to a new folder next to input.

Inputs — `path` **∗**

## pcb_live_drc

Check a temporary snapshot of unsaved PCB with adjacent project rules. No save.

Inputs — `path` **∗**, `revision` **∗**

## pcb_live_edit

Edit live KiCad PCB in mm. Preview defaults true. One undo group, no save. Use exact path and fresh revision. Required fields by action: {"pad_move": "id number at", "move": "id at", "rotate": "id angle", "value": "id value", "text": "id text", "delete": "id", "track": "start end width net layer", "via": "at diameter drill net", "line": "start end width layer", "label": "at text layer", "resize": "id width", "reroute": "id start end", "layer": "id layer", "lock": "id locked", "duplicate": "id at ref"}. move/rotate footprint follows straight track ends at pad centers by default (follow=false detaches); absolute degrees. duplicate copies footprint and nets. pad_move: footprint id, pad number string and absolute at mm. Optional shift_marker moves matching short silk line below a Bench Port pad. Local override only. Use canonical layers. Inspect and DRC after edit, no autorouting. Never blindly retry.

Inputs — `path` **∗**, `revision` **∗**, `operations` **∗**, `preview`

## pcb_live_inspect

Read live selection, active and visible layers, detailed item data by ref, net, or UUID. Page with offset.

Inputs — `path` **∗**, `ref`, `net`, `id`, `selected`, `offset`

## pcb_live_pitch

Set center spacing in mm on one or more two-pad footprints. Anchor pad 1 fixed, pad 2 follows existing axis by default. Straight tracks follow. Moves matching short Bench Port silk marker. Changes board instances only, no library edits or save. Preview default true. Verify connector fit, silk clearance and DRC.

Inputs — `path` **∗**, `revision` **∗**, `refs` **∗**, `pitch_mm` **∗**, `anchor`, `moving`, `follow`, `preview`

## pcb_live_read

Read open board by exact path from pcb_live_status. Includes unsaved geometry, IDs, nets, pads and revision. Pages of 60, mm.

Inputs — `path` **∗**, `offset`

## pcb_live_refill

Refill all zones on the current PCB without saving. Requires apply=true.

Inputs — `path` **∗**, `revision` **∗**, `apply` **∗**

## pcb_live_save

Save all open PCB edits only on explicit request.

Inputs — `path` **∗**, `revision` **∗**, `save_all_current_changes` **∗**

## pcb_live_status

List open KiCad PCB paths only, including projects without an open schematic.

Inputs — none

## pcb_live_view

Change active layer or select board items by reference or UUID. Pass select=[] to clear selection. No changes to copper.

Inputs — `path` **∗**, `revision` **∗**, `active_layer`, `select`

## sch_bom

Export bill of materials. Writes to a new folder next to input.

Inputs — `path` **∗**

## sch_erc

Check schematic electrical rules. Writes to a new folder next to input.

Inputs — `path` **∗**

## sch_live_edit

KiCad 11 live schematic. Use exact project/path/sheet/revision from current read. Defaults to preview. Set preview=false to apply one undoable group, never saves. Coordinates [x,y] mm. place requires library (Library:Symbol), ref, at, optional angle/value/footprint. set needs id UUID and value or footprint. move needs symbol id and at, does not drag wires. wire needs points. junction needs at. label needs at and text. delete needs id. Split wires explicitly at junctions. Read back and verify nets after changes. Do not retry uncertain commits blindly.

Inputs — `project` **∗**, `path` **∗**, `sheet` **∗**, `revision` **∗**, `operations` **∗**, `message`, `preview`

## sch_live_read

Inspect the current KiCad 11 sheet via IPC including unsaved symbols, wires, junctions, labels and net IDs. Use exact project, path and sheet from ipc_status. Returns 100 items at a time, millimeters.

Inputs — `project` **∗**, `path` **∗**, `sheet` **∗**, `offset`

## sch_live_save

Explicitly save the open schematic including user edits. Only when requested. Requires fresh revision and save_all_current_changes=true.

Inputs — `project` **∗**, `path` **∗**, `sheet` **∗**, `revision` **∗**, `save_all_current_changes` **∗**

## sch_pdf

Export schematic PDF. Writes to a new folder next to input.

Inputs — `path` **∗**

## version

Show installed KiCad version

Inputs — none
