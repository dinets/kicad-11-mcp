# Working with KiCad

## Read, preview, apply, verify, save

1. Call `ipc_status` and copy the exact project, directory and sheet. Call `sch_live_read` to get IDs and a current revision. Use offset in steps of 100 for more items.
2. Pass the exact target and revision into `sch_live_edit`. This example shows the shape of a request. Replace the path, revision and UUID with values returned by your own editor.

```json
{
  "project": "LDO33",
  "path": "C:\\Projects\\LDO33\\",
  "sheet": "/",
  "revision": "<current revision>",
  "preview": true,
  "operations": [{"op": "set", "id": "<C1 UUID>", "value": "4.7uF"}]
}
```

3. Review the preview. Set `preview` to false only when ready to apply. An edit group can be undone in KiCad. Use `sch_live_read` again to verify the result and obtain a fresh revision. A preview cannot guarantee that a library part exists or that new wiring is electrically correct.
4. Save with `sch_live_save` using that revision and `save_all_current_changes=true` only after approval. This writes other unsaved changes too. Never repeat a timed-out edit without first inspecting the editor.

Schematic coordinates are absolute [x, y] in mm. Operations include place, set, move, wire, junction, label and delete. Moving a symbol leaves wires in place. Split wires explicitly at junctions. Revision checks cover symbols, lines, junctions and labels. They are not a lock on the entire design. Break up edits exceeding 100 operations or 150 expanded steps.

## PCB and libraries

Use `pcb_live_status` for the absolute board filename, then `pcb_live_read` (60 items per page) or `pcb_live_inspect`. Inspect straight track endpoints after footprint moves. There is no automatic router. Check zones, connections and clearances before saving. Changes to pad spacing affect the board instance only.

For library work, distinguish open editors (`lib_editor_*`) from files (`lib_file_*`). Use the revision from the matching read. A file write uses the complete native S-expression for one item. Close the relevant library editor before applying it. Back up libraries and check the resulting definition. Native protobuf details use nanometers.

## Exports

File tools require absolute local filenames. They write new folders next to the input. Use `pcb_film_wizard` with step options, then preview, then export. Confirm the source, layer, viewing side, mirror, polarity, hole size and print scale before use. Check physical dimensions at 100% scale. Inspect Gerber and drill outputs separately.

See [all tool descriptions](tools.md) and [JSON schemas](tools.json).
