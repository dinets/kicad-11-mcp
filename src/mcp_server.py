import json, os, subprocess, sys, uuid
from pathlib import Path

base = Path(__file__).resolve().parent
cli = Path(
    os.environ.get(
        "KICAD_CLI",
        str(
            Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            / "KiCad/11.0/bin/kicad-cli.exe"
        ),
    )
)
runtime = base
ops = {
    "version": ("version", "", "Show installed KiCad version"),
    "pcb_drc": ("pcb drc", "txt", "Check PCB design rules"),
    "sch_erc": ("sch erc", "txt", "Check schematic electrical rules"),
    "sch_pdf": ("sch export pdf", "pdf", "Export schematic PDF"),
    "sch_bom": ("sch export bom", "csv", "Export bill of materials"),
    "pcb_gerbers": ("pcb export gerbers", "dir", "Export Gerber files"),
    "pcb_drill": ("pcb export drill", "dir", "Export drill files"),
}
tools = []
for name, (cmd, ext, desc) in ops.items():
    fields = (
        {
            "path": {
                "type": "string",
                "description": "Absolute local path of saved .kicad_" + cmd[:3],
            }
        }
        if ext
        else {}
    )
    tools.append(
        dict(
            name=name,
            description=desc
            + (". Writes to a new folder next to input." if ext else ""),
            inputSchema=dict(
                type="object",
                properties=fields,
                required=list(fields),
                additionalProperties=False,
            ),
        )
    )
tools.append(
    dict(
        name="ipc_status",
        description="Read live KiCad IPC version and list open schematic sheets, project names and paths. No edits.",
        inputSchema=dict(type="object", properties={}, additionalProperties=False),
        annotations=dict(readOnlyHint=True),
    )
)
tools.append(
    dict(
        name="ipc_selftest",
        description="Test KiCad 11 editing on a temporary schematic in a dedicated headless process. Never touches the current project.",
        inputSchema=dict(type="object", properties={}, additionalProperties=False),
    )
)
live_names = {
    "ipc_selftest",
    "ipc_status",
    "sch_live_read",
    "sch_live_edit",
    "sch_live_save",
}


def live_schema(name, description, extra, required, readonly):
    fields = {key: {"type": "string"} for key in ["project", "path", "sheet"]}
    fields.update(extra)
    tools.append(
        dict(
            name=name,
            description=description,
            inputSchema=dict(
                type="object",
                properties=fields,
                required=["project", "path", "sheet", *required],
                additionalProperties=False,
            ),
            annotations=dict(readOnlyHint=readonly, destructiveHint=not readonly),
        )
    )


live_schema(
    "sch_live_read",
    "Inspect the current KiCad 11 sheet via IPC including unsaved symbols, wires, junctions, labels and net IDs. Use exact project, path and sheet from ipc_status. Returns 100 items at a time, millimeters.",
    {"offset": {"type": "integer", "minimum": 0}},
    [],
    True,
)
txt = {"type": "string"}
pt = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
operation = {
    "type": "object",
    "additionalProperties": False,
    "required": ["op"],
    "properties": {
        "op": {
            "type": "string",
            "enum": ["place", "set", "move", "wire", "junction", "label", "delete"],
        },
        "id": txt,
        "ref": txt,
        "library": txt,
        "angle": {"type": "integer", "enum": [0, 90, 180, 270]},
        "at": pt,
        "value": txt,
        "footprint": txt,
        "points": {"type": "array", "minItems": 2, "maxItems": 64, "items": pt},
        "text": txt,
    },
}
live_schema(
    "sch_live_edit",
    "KiCad 11 live schematic. Use exact project/path/sheet/revision from current read. Defaults to preview. Set preview=false to apply one undoable group, never saves. Coordinates [x,y] mm. place requires library (Library:Symbol), ref, at, optional angle/value/footprint. set needs id UUID and value or footprint. move needs symbol id and at, does not drag wires. wire needs points. junction needs at. label needs at and text. delete needs id. Split wires explicitly at junctions. Read back and verify nets after changes. Do not retry uncertain commits blindly.",
    {
        "revision": txt,
        "operations": {
            "type": "array",
            "minItems": 1,
            "maxItems": 100,
            "items": operation,
        },
        "message": txt,
        "preview": {"type": "boolean", "default": True},
    },
    ["revision", "operations"],
    False,
)
live_schema(
    "sch_live_save",
    "Explicitly save the open schematic including user edits. Only when requested. Requires fresh revision and save_all_current_changes=true.",
    {"revision": txt, "save_all_current_changes": {"type": "boolean"}},
    ["revision", "save_all_current_changes"],
    False,
)
import hashlib, math


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def register(name, desc, fields, required=(), read=False):
    tools.append(
        dict(
            name=name,
            description=desc,
            inputSchema=dict(
                type="object",
                properties=fields,
                required=list(required),
                additionalProperties=False,
            ),
            annotations=dict(readOnlyHint=read, destructiveHint=not read),
        )
    )


boolean = dict(type="boolean")
num = dict(type="number")
target = {"path": txt, "revision": txt}
actions = {
    "pad_move": "id number at",
    "move": "id at",
    "rotate": "id angle",
    "value": "id value",
    "text": "id text",
    "delete": "id",
    "track": "start end width net layer",
    "via": "at diameter drill net",
    "line": "start end width layer",
    "label": "at text layer",
    "resize": "id width",
    "reroute": "id start end",
    "layer": "id layer",
    "lock": "id locked",
    "duplicate": "id at ref",
}
fields = dict(
    op=dict(type="string", enum=list(actions)),
    id=txt,
    number=txt,
    shift_marker=boolean,
    at=pt,
    start=pt,
    end=pt,
    width=num,
    diameter=num,
    drill=num,
    angle=num,
    layer=txt,
    net=txt,
    ref=txt,
    text=txt,
    value=txt,
    locked=boolean,
    follow=boolean,
)
register(
    "pcb_live_status",
    "List open KiCad PCB paths only, including projects without an open schematic.",
    {},
    read=True,
)
register(
    "pcb_live_read",
    "Read open board by exact path from pcb_live_status. Includes unsaved geometry, IDs, nets, pads and revision. Pages of 60, mm.",
    dict(path=txt, offset=dict(type="integer", minimum=0)),
    ["path"],
    True,
)
register(
    "pcb_live_edit",
    "Edit live KiCad PCB in mm. Preview defaults true. One undo group, no save. Use exact path and fresh revision. Required fields by action: "
    + json.dumps(actions)
    + ". move/rotate footprint follows straight track ends at pad centers by default (follow=false detaches); absolute degrees. duplicate copies footprint and nets. pad_move: footprint id, pad number string and absolute at mm. Optional shift_marker moves matching short silk line below a Bench Port pad. Local override only. Use canonical layers. Inspect and DRC after edit, no autorouting. Never blindly retry.",
    dict(
        **target,
        operations=dict(
            type="array",
            minItems=1,
            maxItems=100,
            items=dict(
                type="object",
                properties=fields,
                required=["op"],
                additionalProperties=False,
            ),
        ),
        preview=dict(type="boolean", default=True),
    ),
    [*target, "operations"],
)
register(
    "pcb_live_save",
    "Save all open PCB edits only on explicit request.",
    dict(**target, save_all_current_changes=boolean),
    [*target, "save_all_current_changes"],
)
register(
    "pcb_live_refill",
    "Refill all zones on the current PCB without saving. Requires apply=true.",
    dict(**target, apply=boolean),
    [*target, "apply"],
)
register(
    "pcb_live_drc",
    "Check a temporary snapshot of unsaved PCB with adjacent project rules. No save.",
    target,
    target,
    True,
)
register(
    "pcb_film",
    "Export saved local .kicad_pcb as 1:1 monochrome film in a new folder. One file per selected layer, optional outline. Default B.Cu positive, no mirror. Drill 0 none, 1 small, 2 actual. Choose polarity and mirror explicitly for process.",
    dict(
        path=txt,
        layers=dict(type="array", items=txt, minItems=1, maxItems=40),
        format=dict(type="string", enum=["pdf", "svg"]),
        mirror=boolean,
        negative=boolean,
        outline=boolean,
        drill=dict(type="integer", enum=[0, 1, 2]),
    ),
    ["path"],
)


def command(args):
    p = subprocess.run(
        [str(cli), *map(str, args)],
        capture_output=True,
        timeout=60,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    check(p.returncode == 0, (p.stdout + p.stderr).decode("utf8", "replace")[-800:])


def film(a):
    raw = Path(a["path"])
    check(
        raw.is_absolute() and not raw.drive.startswith(chr(92)), "Local path required"
    )
    src = raw.resolve(strict=True)
    check(src.is_file() and src.suffix.lower() == ".kicad_pcb", "Expected PCB")
    layers = a.get("layers", ["B.Cu"])
    valid = (
        {s + "." + v for s in "FB" for v in ("Cu", "Mask", "Paste", "SilkS", "Fab")}
        | {"In%d.Cu" % i for i in range(1, 31)}
        | {"Edge.Cuts"}
    )
    check(
        isinstance(layers, list)
        and 1 <= len(layers) <= 40
        and len(set(layers)) == len(layers)
        and set(layers) <= valid,
        "Invalid layers",
    )
    fmt = a.get("format", "pdf")
    drill = a.get("drill", 0)
    check(
        fmt in ("pdf", "svg") and type(drill) == int and drill in range(3),
        "Invalid format or drill",
    )
    for flag in ("mirror", "negative", "outline"):
        check(type(a.get(flag, False)) == bool, "Invalid flag")
    folder = src.parent / ("KiCad-film-" + uuid.uuid4().hex[:12])
    folder.mkdir()
    files = []
    for layer in layers:
        name = (
            layer
            + ("-mirror" if a.get("mirror") else "")
            + ("-negative" if a.get("negative") else "-positive")
        )
        out = folder / (name + "." + fmt)
        opts = [
            "--mode-single",
            "--black-and-white",
            "--scale",
            "1",
            "--drill-shape-opt",
            drill,
            "--check-zones",
        ]
        opts += (
            ["--no-property-popups"]
            if fmt == "pdf"
            else ["--exclude-drawing-sheet", "--fit-page-to-board"]
        )
        opts += ["--" + f for f in ("negative", "mirror") if a.get(f)]
        command(
            [
                "pcb",
                "export",
                fmt,
                "-o",
                out,
                "--layers",
                layer
                + (",Edge.Cuts" if a.get("outline") and layer != "Edge.Cuts" else ""),
                *opts,
                src,
            ]
        )
        check(out.is_file() and out.stat().st_size > 100, "Empty export")
        files.append(str(out))
    return json.dumps(dict(files=files, scale="1:1", source="saved PCB", options=a))


import re, shutil, tempfile

pitch_fields = dict(
    **target,
    refs=dict(type="array", items=txt, minItems=1, maxItems=100),
    pitch_mm=num,
    anchor=txt,
    moving=txt,
    follow=boolean,
    preview=boolean,
)
register(
    "pcb_live_pitch",
    "Set center spacing in mm on one or more two-pad footprints. Anchor pad 1 fixed, pad 2 follows existing axis by default. Straight tracks follow. Moves matching short Bench Port silk marker. Changes board instances only, no library edits or save. Preview default true. Verify connector fit, silk clearance and DRC.",
    pitch_fields,
    [*target, "refs", "pitch_mm"],
)
register(
    "pcb_live_inspect",
    "Read live selection, active and visible layers, detailed item data by ref, net, or UUID. Page with offset.",
    dict(
        path=txt,
        ref=txt,
        net=txt,
        id=txt,
        selected=boolean,
        offset=dict(type="integer", minimum=0),
    ),
    ["path"],
    True,
)
register(
    "pcb_live_view",
    "Change active layer or select board items by reference or UUID. Pass select=[] to clear selection. No changes to copper.",
    dict(
        **target, active_layer=txt, select=dict(type="array", items=txt, maxItems=200)
    ),
    target,
)


def choices(*x):
    return dict(type="string", enum=list(x))


film_fields = dict(
    path=txt,
    revision=txt,
    source=choices("live", "saved"),
    step=choices("options", "preview", "export"),
    preset=choices("bottom", "top", "both", "masks", "silk", "custom"),
    layers=dict(type="array", items=txt, minItems=1, maxItems=12),
    mirror=choices("none", "front", "back", "all"),
    polarity=choices("positive", "negative"),
    holes=choices("none", "pilot", "actual"),
    outline=boolean,
    format=choices("pdf", "svg", "both"),
)
register(
    "pcb_film_wizard",
    "Film Wizard for PCB phototools. options lists settings. Use preview for actual 1:1 SVG proofs, then export for PDF/SVG and recipe. Default source live requires revision from pcb_live_read, includes unsaved edits. Saved uses file on disk. Confirm which side faces resist and polarity with user. One film per layer. Mirror front/back independently. No PCB save.",
    film_fields,
    ["path", "step"],
)


def project_files(src, tmp, library=False):
    for ext in (".kicad_pro", ".kicad_dru"):
        if src.with_suffix(ext).is_file():
            shutil.copyfile(src.with_suffix(ext), tmp.with_suffix(ext))
    table = src.parent / "fp-lib-table"
    if library and table.is_file():
        raw = table.read_text(encoding="utf8")
        for lib in set(re.findall(r"\$\{KIPRJMOD\}/([\w.-]+\.pretty)", raw)):
            folder = src.parent / lib
            if folder.is_dir() and folder.resolve().parent == src.parent:
                (tmp.parent / lib).mkdir()
                for fp in folder.glob("*.kicad_mod"):
                    if fp.is_file() and fp.resolve().parent == folder.resolve():
                        shutil.copyfile(fp, tmp.parent / lib / fp.name)
        (tmp.parent / "fp-lib-table").write_text(raw, encoding="utf8")


def wizard(a, data=None):
    presets = {
        "bottom": ["B.Cu"],
        "top": ["F.Cu"],
        "both": ["F.Cu", "B.Cu"],
        "masks": ["F.Mask", "B.Mask"],
        "silk": ["F.SilkS", "B.SilkS"],
    }
    step = a["step"]
    if step == "options":
        return dict(
            presets=presets,
            options={k: v["enum"] for k, v in film_fields.items() if "enum" in v},
            scale="1:1",
            note="Positive = features black. Print actual size. Check the viewing side before exposure.",
        )
    check(step in ["preview", "export"], "Invalid wizard step")
    raw = Path(a["path"])
    check(
        raw.is_absolute() and not raw.drive.startswith(chr(92)), "Local board required"
    )
    src = raw.resolve(strict=True)
    check(src.suffix.lower() == ".kicad_pcb" and src.is_file(), "Invalid board")
    layers = a.get("layers", presets.get(a.get("preset", "bottom")))
    check(
        isinstance(layers, list)
        and 1 <= len(layers) <= 12
        and len(layers) == len(set(layers)),
        "Choose 1-12 different layers",
    )
    for k, v in film_fields.items():
        if k in a and "enum" in v:
            check(a[k] in v["enum"], "Invalid " + k)
    mirror = a.get("mirror", "none")
    formats = (
        ["svg"]
        if step == "preview"
        else (["svg", "pdf"] if a.get("format") == "both" else [a.get("format", "pdf")])
    )
    out = src.parent / ("KiCad-Film-" + step + "-" + uuid.uuid4().hex[:10])
    folder = src.parent / (".film-work-" + uuid.uuid4().hex)
    folder.mkdir()
    try:
        tmp = Path(folder) / src.name
        if data is None:
            shutil.copyfile(src, tmp)
        else:
            tmp.write_text(data, encoding="utf8")
        project_files(src, tmp)
        records = []
        for layer in layers:
            side = (
                "front"
                if layer.startswith("F.")
                else "back"
                if layer.startswith("B.")
                else "inner"
            )
            flip = mirror in ("all", side)
            for fmt in formats:
                opts = dict(
                    path=str(tmp),
                    format=fmt,
                    layers=[layer],
                    mirror=flip,
                    negative=a.get("polarity", "positive") == "negative",
                    drill=["none", "pilot", "actual"].index(a.get("holes", "none")),
                    outline=a.get("outline", False),
                )
                f = Path(json.loads(film(opts))["files"][0])
                records.append(
                    (
                        f,
                        dict(
                            file=f.name,
                            layer=layer,
                            mirrored=flip,
                            negative=opts["negative"],
                            drill=opts["drill"],
                            outline=opts["outline"],
                        ),
                    )
                )
        out.mkdir()
        for f, _ in records:
            shutil.copyfile(f, out / f.name)
        recipe = dict(
            step=step,
            source="live" if data is not None else "saved",
            board=src.name,
            scale="1:1",
            print="Actual size, disable fit to page",
            revision=hashlib.sha256(tmp.read_bytes()).hexdigest(),
            films=[v for _, v in records],
        )
        (out / "film.json").write_text(json.dumps(recipe, indent=2), encoding="utf8")
        return dict(folder=str(out), **recipe)
    finally:
        shutil.rmtree(folder)


kind = choices("symbol", "footprint")
library_key = dict(kind=kind, library=txt, name=txt)
editor_key = dict(**library_key, revision=txt)
register(
    "lib_editor_open",
    "Open KiCad Symbol or Footprint Editor via KiCad IPC tool action in a running KiCad project. For footprint only, optional library and name load an item into an already opened editor. Never overwrites pending changes.",
    library_key,
    ["kind"],
)
register(
    "lib_editor_status",
    "List active Symbol and Footprint Editor documents with exact library nickname and name, modified flag and errors per editor.",
    {},
    [],
    True,
)
register(
    "lib_search",
    "Search loaded KiCad symbols or footprints, optional library nickname. Returns up to 80 matches from offset.",
    dict(kind=kind, library=txt, query=txt, offset=dict(type="integer", minimum=0)),
    ["kind"],
    True,
)
register(
    "lib_definition",
    "Read a library symbol or footprint definition by exact nickname and name without editing. Native KiCad protobuf JSON in chunks, lengths in nm.",
    dict(**library_key, offset=dict(type="integer", minimum=0)),
    library_key,
    True,
)
register(
    "lib_editor_read",
    "Read active editor including unsaved item IDs, types, coordinates in mm and fresh revision. Set detail=true for native protobuf JSON (nanometers) or filter by id. Offset pages of 40.",
    dict(**library_key, detail=boolean, id=txt, offset=dict(type="integer", minimum=0)),
    library_key,
    True,
)
register(
    "lib_editor_save",
    "Explicitly save current library editor changes. Use copy_to=Library:Name for a new copy without overwrite. Requires confirm=true.",
    dict(**editor_key, copy_to=txt, confirm=boolean),
    [*editor_key, "confirm"],
)
register(
    "lib_editor_select",
    "Select current editor items by UUID. Empty array clears selection.",
    dict(**editor_key, ids=dict(type="array", items=txt, maxItems=250)),
    [*editor_key, "ids"],
)
lib_op = dict(
    type="object",
    additionalProperties=False,
    required=["op"],
    properties=dict(
        op=choices(
            "pin",
            "pad",
            "label",
            "line",
            "graphic",
            "field",
            "change",
            "duplicate",
            "delete",
        ),
        id=txt,
        at=pt,
        start=pt,
        end=pt,
        size=pt,
        width=num,
        drill=num,
        number=txt,
        name=txt,
        text=txt,
        length=num,
        direction=txt,
        electrical=txt,
        shape=txt,
        visible=boolean,
        layer=txt,
        style=choices("pth", "smd"),
        patch_json=txt,
    ),
)
register(
    "lib_editor_edit",
    "Live symbol and footprint item edits. Use latest read and preview first. Applies one undo group, no save. Absolute [x,y] mm. pin requires at, number, name, optional direction RIGHT/LEFT/UP/DOWN, electrical PASSIVE/INPUT/OUTPUT/POWER_INPUT etc, length and shape. pad requires at, number, size [w,h], style smd or pth with drill, shape CIRCLE/RECTANGLE/OVAL. label: text and at. line: footprint start,end,width,layer. graphic and field: symbol patch_json. change, duplicate or delete use id. patch_json merges native fields from detail read, arrays replaced, nm. Use save separately. Verify readback.",
    dict(
        **editor_key,
        operations=dict(type="array", minItems=1, maxItems=100, items=lib_op),
        preview=dict(type="boolean", default=True),
    ),
    [*editor_key, "operations"],
)


def library_worker(tool, a, k):
    from check_ipc import DocumentType, Vector2, xy
    from kipy.kicad import LibraryType
    from kipy.symbol import SymbolDocument
    from kipy.footprint import FootprintDocument
    from kipy.schematic_types import (
        SchematicPin,
        SchematicText,
        SchematicGraphicShape,
        SchematicField,
    )
    from kipy.board_types import Pad, BoardText, BoardSegment, BoardLayer
    from google.protobuf.json_format import MessageToDict, ParseDict

    kinds = {
        "symbol": (DocumentType.DOCTYPE_SYMBOL, SymbolDocument, LibraryType.LT_SYMBOL),
        "footprint": (
            DocumentType.DOCTYPE_FOOTPRINT,
            FootprintDocument,
            LibraryType.LT_FOOTPRINT,
        ),
    }

    def docs(t):
        ty, cls, _ = kinds[t]
        return [cls(k._client, d) for d in k.get_open_documents(ty)]

    if tool == "lib_editor_status":
        result = {}
        for t in kinds:
            try:
                result[t] = [
                    dict(
                        library=d.library,
                        name=d.name,
                        modified=d.is_document_modified(),
                    )
                    for d in docs(t)
                ]
            except Exception as e:
                result[t] = dict(unavailable=str(e)[:300])
        return result
    t = a["kind"]
    ty, cls, lt = kinds[t]
    lib = a.get("library", "")
    name = a.get("name", "")
    off = a.get("offset", 0)
    check(type(off) == int and off >= 0, "Invalid offset")

    def native(x):
        return MessageToDict(x.proto, preserving_proto_field_name=True)

    if tool == "lib_editor_open":
        if lib or name:
            check(
                lib and name and t == "footprint",
                "Load by name is supported only for footprints. Open the editor first.",
            )
            check(
                not any(d.is_document_modified() for d in docs(t)),
                "Save or review pending changes before switching",
            )
            k.open_library_item(lib, name, ty)
            return dict(requested=lib + ":" + name, verify="lib_editor_status")
        response = k.run_action(
            {
                "symbol": "common.Control.showSymbolEditor",
                "footprint": "common.Control.showFootprintEditor",
            }[t]
        )
        status = (
            response.DESCRIPTOR.fields_by_name["status"]
            .enum_type.values_by_number[response.status]
            .name
        )
        check(
            status == "RAS_OK",
            "Editor action unavailable: "
            + status
            + ". Open a KiCad project and matching schematic or PCB first.",
        )
        return dict(requested=t, status=status, verify="lib_editor_status")
    if tool == "lib_search":
        q = a.get("query", "").casefold()
        ids = sorted(
            i.library + ":" + i.name
            for i in k.get_library_items(lt, [lib] if lib else [])
            if q in (i.library + ":" + i.name).casefold()
        )
        return dict(total=len(ids), matches=ids[off : off + 80])
    if tool == "lib_definition":
        getter = k.get_library_symbol if t == "symbol" else k.get_library_footprint
        raw = json.dumps(native(getter(lib + ":" + name)), ensure_ascii=False)
        return dict(length=len(raw), offset=off, definition=raw[off : off + 24000])
    matches = [
        d for d in docs(t) if d.library == lib and d.name == name and name and lib
    ]
    check(
        len(matches) == 1,
        "Expected one matching open editor. Refresh lib_editor_status.",
    )
    doc = matches[0]

    def snapshot():
        items = list(doc.get_items())
        payload = json.dumps(
            [t, lib, name, sorted((x.id.value, native(x)) for x in items)],
            sort_keys=True,
        )
        return items, hashlib.sha256(payload.encode()).hexdigest()

    items, rev = snapshot()
    byid = {x.id.value: x for x in items}

    def info(x):
        d = dict(id=x.id.value, kind=type(x).__name__)
        for key in ("position", "start", "end"):
            v = getattr(x, key, None)
            if isinstance(v, Vector2):
                d["at" if key == "position" else key] = xy(v)
        if isinstance(x, (Pad, SchematicPin)):
            d["number"] = x.number
        if isinstance(x, SchematicPin):
            d.update(name=x.name, length=x.length / 1e6, visible=x.visible)
        if isinstance(x, Pad):
            d["sizes"] = [xy(c.size) for c in x.padstack.copper_layers]
            d["drill"] = xy(x.padstack.drill.diameter)
        if isinstance(x, (BoardText, SchematicText)):
            d["text"] = x.value
        if a.get("detail") or tool == "lib_editor_edit":
            d["native"] = native(x)
        return d

    if tool == "lib_editor_read":
        data = items if "id" not in a else [byid[a["id"]]]
        return dict(
            revision=rev,
            modified=doc.is_document_modified(),
            total=len(data),
            items=[info(x) for x in data[off : off + 40]],
        )
    check(a["revision"] == rev, "Editor changed. Read again.")
    if tool == "lib_editor_save":
        check(a.get("confirm") is True, "Explicit save required")
        if "copy_to" in a:
            check(re.fullmatch(r"[^:/\\]+:[^:/\\]+", a["copy_to"]), "Use Library:Name")
            doc.save_as(a["copy_to"], overwrite=False)
            return dict(copy=a["copy_to"])
        doc.save()
        return dict(saved=not doc.is_document_modified())
    if tool == "lib_editor_select":
        picked = [byid[i] for i in a["ids"]]
        doc.clear_selection()
        if picked:
            doc.add_to_selection(picked)
        return dict(ids=[x.id.value for x in doc.get_selection()])
    check(tool == "lib_editor_edit", "Unknown editor operation")
    constructors = {
        "symbol": dict(
            pin=SchematicPin,
            label=SchematicText,
            graphic=SchematicGraphicShape,
            field=SchematicField,
        ),
        "footprint": dict(pad=Pad, label=BoardText, line=BoardSegment),
    }[t]

    def mm(v):
        check(
            type(v) in (int, float) and 0.000001 <= v <= 1000, "Invalid dimension in mm"
        )
        return round(v * 1e6)

    def point(v):
        check(
            len(v) == 2 and all(type(n) in (int, float) and abs(n) < 2000 for n in v),
            "Expected [x,y] in mm",
        )
        return Vector2.from_xy_mm(*v)

    def enum(x, key, value):
        return (
            x.proto.DESCRIPTOR.fields_by_name[key]
            .enum_type.values_by_name[value]
            .number
        )

    changes = []
    seen = set()
    check(1 <= len(a["operations"]) <= 100, "Expected 1-100 operations")
    for o in a["operations"]:
        op = o["op"]
        action = "create"
        allowed = {"op", "patch_json"}
        if op in ("change", "duplicate", "delete"):
            allowed.add("id")
            x = byid[o["id"]]
            check(
                not getattr(x, "locked", False) and o["id"] not in seen,
                "Locked or repeated item",
            )
            if op == "duplicate":
                x = x.clone()
            else:
                seen.add(o["id"])
                action = op
            if op == "delete":
                check(set(o) == {"op", "id"}, "Unexpected delete fields")
                changes.append((action, x))
                continue
        else:
            check(op in constructors, "Unsupported for this editor")
            x = constructors[op]()
        new = op in constructors
        if isinstance(x, (SchematicPin, Pad, BoardText, SchematicText)):
            allowed.add("at")
            if new or "at" in o:
                x.position = point(o["at"])
        if isinstance(x, (SchematicPin, Pad)):
            allowed.add("number")
            if new or "number" in o:
                x.number = o["number"]
        if isinstance(x, SchematicPin):
            allowed.update(
                ("name", "direction", "electrical", "length", "shape", "visible")
            )
            if new or "name" in o:
                x.name = o["name"]
            if new:
                x.name_text_size = x.number_text_size = mm(1.27)
            if new or "visible" in o:
                x.visible = o.get("visible", True)
            if new or "length" in o:
                x.length = mm(o.get("length", 2.54))
            for key, field, prefix, default in [
                ("direction", "orientation", "SPO_", "RIGHT"),
                ("electrical", "electrical_type", "EPT_", "PASSIVE"),
                ("shape", "shape", "SPS_", "LINE"),
            ]:
                if new or key in o:
                    setattr(
                        x, field, enum(x, field, prefix + o.get(key, default).upper())
                    )
        if isinstance(x, Pad):
            allowed.update(("size", "shape", "drill"))
            if new:
                allowed.add("style")
                smd = o.get("style", "pth") == "smd"
                x.pad_type = enum(x, "type", "PT_SMD" if smd else "PT_PTH")
                x.padstack.layers = (
                    [BoardLayer.BL_F_Cu, BoardLayer.BL_F_Paste, BoardLayer.BL_F_Mask]
                    if smd
                    else [
                        BoardLayer.BL_F_Cu,
                        *[BoardLayer.Value("BL_In%d_Cu" % i) for i in range(1, 31)],
                        BoardLayer.BL_B_Cu,
                        BoardLayer.BL_F_Mask,
                        BoardLayer.BL_B_Mask,
                    ]
                )
                check(smd or "drill" in o, "PTH pad needs drill")
            if new or "size" in o or "shape" in o:
                check(
                    len(x.padstack.copper_layers) == 1,
                    "Use native patch for custom pad stacks",
                )
                c = x.padstack.copper_layers[0]
                if new or "size" in o:
                    c.size = Vector2.from_xy(*map(mm, o["size"]))
                if new or "shape" in o:
                    c.shape = enum(
                        c, "shape", "PSS_" + o.get("shape", "RECTANGLE").upper()
                    )
            if "drill" in o:
                check(x.pad_type != enum(x, "type", "PT_SMD"), "SMD pads have no drill")
                d = x.padstack.drill
                diam = mm(o["drill"])
                d.diameter = Vector2.from_xy(diam, diam)
                d.shape = enum(d, "shape", "DS_CIRCLE")
                d.start_layer = BoardLayer.BL_F_Cu
                d.end_layer = BoardLayer.BL_B_Cu
            if "size" in o or "drill" in o:
                check(
                    all(
                        min(c.size.x, c.size.y)
                        > max(x.padstack.drill.diameter.x, x.padstack.drill.diameter.y)
                        for c in x.padstack.copper_layers
                    ),
                    "Check drill and pad size",
                )
        if isinstance(x, (BoardText, SchematicText)):
            allowed.add("text")
            if new or "text" in o:
                x.value = o["text"]
            if new:
                attrs = x.attributes if t == "footprint" else x.text.attributes
                attrs.size = point([1, 1])
                attrs.stroke_width = mm(0.15)
        if isinstance(x, BoardSegment):
            allowed.update(("start", "end", "width"))
            if new or "start" in o:
                x.start = point(o["start"])
            if new or "end" in o:
                x.end = point(o["end"])
            if new or "width" in o:
                x.attributes.stroke.width = mm(o.get("width", 0.15))
        if isinstance(x, (BoardText, BoardSegment)):
            allowed.add("layer")
            if new or "layer" in o:
                x.layer = BoardLayer.Value(
                    "BL_" + o.get("layer", "F.SilkS").replace(".", "_")
                )
        check(not set(o) - allowed, "Wrong fields: " + str(set(o) - allowed))
        if new and op in ("graphic", "field"):
            check("patch_json" in o, "Supply native JSON")
        if "patch_json" in o:
            patch = json.loads(o["patch_json"])
            check(
                type(patch) == dict
                and not {"id", "parent", "locked", "net"} & patch.keys(),
                "Protected identity or invalid patch",
            )
            ParseDict(patch, x.proto)
        changes.append((action, x))
    plan = [dict(action=act, item=info(x)) for act, x in changes]
    if a.get("preview", True) is not False:
        return dict(preview=True, changes=plan)
    check(snapshot()[1] == rev, "Editor changed while planning")
    commit = doc.begin_commit()
    try:
        for act, x in changes:
            if act == "delete":
                doc.remove_items([x])
            elif act == "change":
                check(len(doc.update_items([x])) == 1, "Update failed")
            else:
                check(len(doc.create_items([x])) == 1, "Creation failed")
        doc.push_commit(commit, "Library edits via MCP")
    except Exception:
        doc.drop_commit(commit)
        raise
    return dict(committed=True, saved=False, verify="lib_editor_read")


file_key = dict(path=txt, name=txt)
register(
    "lib_file_read",
    "Read saved .kicad_sym or .pretty directory by absolute local path. List items or provide name for exact native S-expression. Revision and offset for paging. No unsaved data.",
    dict(**file_key, offset=dict(type="integer", minimum=0)),
    ["path"],
    True,
)
register(
    "lib_file_write",
    "Create or replace a single named item in a project library, including a new .pretty or .kicad_sym. Use complete native (symbol ...) or (footprint ...) S-expression and revision from read, or NEW for a new library. Preview validates via KiCad SVG and is default. Close this library in editors before commit, preview=false applies atomically with backup. No library table changes.",
    dict(**file_key, revision=txt, definition=txt, preview=boolean),
    [*file_key, "revision", "definition"],
)
register(
    "lib_file_svg",
    "Render an existing named symbol or footprint from a saved library to an SVG proof folder. Path to .kicad_sym or .pretty.",
    file_key,
    file_key,
)


def spans(s):
    level = 0
    start = 0
    comment = False
    quote = False
    esc = False
    for i, ch in enumerate(s):
        if comment:
            if ch in "\r\n":
                comment = False
        elif quote:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                quote = False
        elif ch == '"':
            quote = True
        elif ch == ";":
            comment = True
        elif ch == "(":
            if level == 1:
                start = i
            level += 1
        elif ch == ")":
            level -= 1
            check(level >= 0, "Unbalanced parentheses")
            if level == 1:
                yield start, i + 1
            if level == 0:
                check(not s[i + 1 :].strip(), "Unexpected trailing content")
    check(level == 0 and not quote, "Incomplete library data")


def lib_file(tool, a):
    p = Path(a["path"])
    check(
        p.is_absolute()
        and re.fullmatch("[a-zA-Z]:", p.drive)
        and ":" not in str(p)[2:]
        and not p.is_symlink(),
        "Local path required",
    )
    p = p.resolve()
    check(
        p.suffix in (".kicad_sym", ".pretty") and p.parent.is_dir(),
        "Expected local symbol library or .pretty path",
    )
    sym = p.suffix == ".kicad_sym"
    name = a.get("name", "")
    if name:
        check(
            re.fullmatch(r"[\w.+()~-][\w .+()~-]{0,159}", name)
            and name not in (".", "..")
            and not name.endswith((" ", ".")),
            "Invalid part name",
        )
    write = tool == "lib_file_write"
    check(name or tool == "lib_file_read", "Name required")
    if sym:
        raw = p.read_bytes() if p.exists() else b""
        src = (
            raw.decode("utf-8-sig")
            if raw
            else "(kicad_symbol_lib (version 20231120) (generator kicad_symbol_editor)\n)"
        )
        check(src.lstrip().startswith("(kicad_symbol_lib"), "Unexpected library")
        index = {}
        for i, j in spans(src):
            m = re.match(r'\(symbol\s+"([^"]+)"', src[i:j])
            if m:
                index[m[1]] = (i, j)
        names = sorted(index)
        definition = src[slice(*index[name])] if name in index else None
        dest = p
        rev = hashlib.sha256(raw).hexdigest() if p.exists() else "NEW"
    else:
        check(not p.exists() or p.is_dir(), "Invalid .pretty library")
        names = sorted(x.stem for x in p.glob("*.kicad_mod") if x.is_file())
        dest = p / (name + ".kicad_mod")
        check(
            not dest.is_symlink() and dest.resolve().parent == p,
            "Invalid footprint path",
        )
        raw = dest.read_bytes() if dest.exists() else b""
        definition = raw.decode("utf-8-sig") if raw else None
        rev = hashlib.sha256(raw).hexdigest() if dest.exists() else "NEW"
    if tool == "lib_file_read":
        off = a.get("offset", 0)
        if name:
            return dict(
                revision=rev,
                exists=definition is not None,
                length=len(definition or ""),
                definition=(definition or "")[off : off + 24000],
            )
        return dict(
            revision=rev if sym else None,
            total=len(names),
            items=names[off : off + 100],
        )
    if write:
        check(a["revision"] == rev, "Library changed. Read again by name")
        definition = a["definition"].strip()
        tag = "symbol" if sym else "footprint"
        check(
            re.match(r"\(" + tag + r'\s+"' + re.escape(name) + r'"\s', definition),
            "Expected one matching native definition",
        )
        list(spans(definition))
        if sym:
            i, j = index.get(name, (src.rfind(")"), src.rfind(")")))
            new = src[:i] + definition + "\n" + src[j:]
        else:
            new = definition + "\n"
    else:
        check(definition is not None, "Missing item")
        new = src if sym else definition
    proof = p.parent / ("KiCad-proof-" + uuid.uuid4().hex[:12])
    proof.mkdir()
    staged = proof / ("staged.kicad_sym" if sym else "staged.pretty")
    if not sym:
        staged.mkdir()
    candidate = staged if sym else staged / dest.name
    candidate.write_text(new, encoding="utf8")
    command(
        [
            "sym" if sym else "fp",
            "export",
            "svg",
            "-o",
            proof,
            "--symbol" if sym else "--footprint",
            name,
            staged,
        ]
    )
    svg = [str(f) for f in proof.glob("*.svg") if f.stat().st_size > 100]
    check(svg, "KiCad did not render the item")
    candidate.unlink()
    if not sym:
        staged.rmdir()
    result = dict(proofs=svg, revision=rev)
    if not write or a.get("preview", True) is not False:
        return dict(result, preview=True)
    check(
        (dest.exists() and rev != "NEW" and dest.read_bytes() == raw)
        or (not dest.exists() and rev == "NEW"),
        "File changed during validation",
    )
    if not sym:
        p.mkdir(exist_ok=True)
    if dest.exists():
        backup = proof / (dest.name + ".bak")
        shutil.copy2(dest, backup)
        result["backup"] = str(backup)
    tmp = dest.with_name("." + uuid.uuid4().hex + ".tmp")
    tmp.write_text(new, encoding="utf8")
    if rev == "NEW":
        tmp.rename(dest)
    else:
        os.replace(tmp, dest)
    return dict(
        result,
        saved=str(dest),
        new_revision=hashlib.sha256(dest.read_bytes()).hexdigest(),
    )


def worker(name, a, k):
    if name.startswith("lib_"):
        return library_worker(name, a, k)
    import tempfile, shutil
    from kipy.board import Board
    from kipy.board_types import (
        FootprintInstance as FP,
        Track,
        ArcTrack,
        Via,
        BoardText,
        BoardSegment,
        Angle,
        BoardLayer,
    )
    from check_ipc import DocumentType, xy, Vector2

    docs = k.get_open_documents(DocumentType.DOCTYPE_PCB)
    boards = [
        (str((Path(d.project.path) / d.board_filename).resolve()), d) for d in docs
    ]
    if name == "pcb_live_status":
        return dict(boards=[p for p, d in boards])
    matches = [d for p, d in boards if p == a["path"]]
    check(len(matches) == 1, "Refresh PCB status. Expected exactly one matching board")
    b = Board(k._client, matches[0])

    def snap():
        data = b.get_as_string()
        return data, hashlib.sha256(data.encode()).hexdigest()

    data, rev = snap()
    if name not in ("pcb_live_read", "pcb_live_inspect"):
        check(a.get("revision") == rev, "PCB changed. Read again")
    if name == "pcb_film_wizard":
        return wizard(a, data)
    if name == "pcb_live_save":
        check(a.get("save_all_current_changes") is True, "Explicit save required")
        b.save()
        return dict(saved=not b.is_document_modified())
    if name == "pcb_live_refill":
        check(a.get("apply") is True, "Explicit apply required")
        b.refill_zones()
        return dict(refilled=True, saved=False)
    if name == "pcb_live_drc":
        src = Path(a["path"])
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder) / src.name
            tmp.write_text(data, encoding="utf8")
            project_files(src, tmp, True)
            out = tmp.with_suffix(".txt")
            command(["pcb", "drc", "--refill-zones", "-o", out, tmp])
            return dict(
                revision=rev,
                report=out.read_text(encoding="utf8", errors="replace")[:30000],
            )
    items = [
        *b.get_footprints(),
        *b.get_tracks(),
        *b.get_vias(),
        *b.get_text(),
        *b.get_shapes(),
        *b.get_zones(),
    ]
    nets = {n.name: n for n in b.get_nets()}
    byid = {x.id.value: x for x in items}

    def describe(x):
        d = dict(kind=type(x).__name__, id=x.id.value, locked=x.locked)
        if hasattr(x, "layer"):
            d["layer"] = BoardLayer.Name(x.layer)[3:].replace("_", ".")
        if hasattr(x, "net"):
            d["net"] = x.net.name
        for field in ("position", "start", "end", "mid", "center"):
            v = getattr(x, field, None)
            if isinstance(v, Vector2):
                d["at" if field == "position" else field] = xy(v)
        if isinstance(x, FP):
            d.update(
                ref=x.reference_field.text.value,
                value=x.value_field.text.value,
                angle=x.orientation.degrees,
                pads=[
                    dict(number=p.number, net=p.net.name, at=xy(p.position))
                    for p in x.definition.pads
                ],
            )
        if isinstance(x, BoardText):
            d["text"] = x.value
        if isinstance(x, (Track, ArcTrack)):
            d["width"] = x.width / 1e6
        if isinstance(x, Via):
            d.update(diameter=x.diameter / 1e6, drill=x.drill_diameter / 1e6)
        return d

    if name == "pcb_live_read":
        i = a.get("offset", 0)
        check(type(i) == int and i >= 0, "Invalid offset")
        return dict(
            path=a["path"],
            revision=rev,
            modified=b.is_document_modified(),
            total=len(items),
            nets=list(nets),
            items=[describe(x) for x in items[i : i + 60]],
        )

    def resolve_item(token):
        matches = [
            x
            for x in items
            if x.id.value == token
            or (isinstance(x, FP) and x.reference_field.text.value == token)
        ]
        check(
            len(matches) == 1, "Unknown or ambiguous reference or UUID: " + str(token)
        )
        return matches[0]

    if name == "pcb_live_view":
        selected = [resolve_item(t) for t in a.get("select", [])]
        if "active_layer" in a:
            layer = b.get_layer_by_name(a["active_layer"])
            check(layer in b.get_enabled_layers(), "Unknown or disabled layer")
            b.set_active_layer(layer)
        if "select" in a:
            b.clear_selection()
            if selected:
                b.add_to_selection(selected)
        return dict(
            selection=[x.id.value for x in b.get_selection()],
            active=b.get_layer_name(b.get_active_layer()),
        )
    if name == "pcb_live_inspect":
        selected = {x.id.value for x in b.get_selection()}
        matches = []
        for x in items:
            if a.get("selected") and x.id.value not in selected:
                continue
            if "id" in a and x.id.value != a["id"]:
                continue
            d = describe(x)
            if "ref" in a and d.get("ref") != a["ref"]:
                continue
            if (
                "net" in a
                and d.get("net") != a["net"]
                and not any(p["net"] == a["net"] for p in d.get("pads", []))
            ):
                continue
            matches.append(d)
        i = a.get("offset", 0)
        return dict(
            revision=rev,
            selected=list(selected),
            active=b.get_layer_name(b.get_active_layer()),
            visible=[
                BoardLayer.Name(l)[3:].replace("_", ".") for l in b.get_visible_layers()
            ],
            total=len(matches),
            items=matches[i : i + 60],
        )
    if name == "pcb_live_pitch":
        pitch = a["pitch_mm"]
        refs = a["refs"]
        check(
            type(pitch) in (float, int)
            and 0.01 <= pitch <= 500
            and isinstance(refs, list)
            and 1 <= len(refs) <= 100
            and len(set(refs)) == len(refs),
            "Check pitch and unique references",
        )
        operations = []
        for ref in refs:
            f = resolve_item(ref)
            check(
                isinstance(f, FP) and len(f.definition.pads) == 2,
                "Only two-pad footprints supported for pitch",
            )
            pads = {p.number: p for p in f.definition.pads}
            u = pads[a.get("anchor", "1")].position
            pad = pads[a.get("moving", "2")]
            v = pad.position
            delta = v - u
            length = math.hypot(delta.x, delta.y)
            check(length > 0, "Invalid or coincident pad pair")
            dest = [
                round((p + q * pitch * 1e6 / length) / 1e6, 6)
                for p, q in [(u.x, delta.x), (u.y, delta.y)]
            ]
            if dest == xy(v):
                continue
            marker = any(
                isinstance(s, BoardSegment)
                and s.layer == BoardLayer.BL_F_SilkS
                and s.start.x == v.x - 500000
                and s.start.y == v.y + 1920000
                and s.end.x == v.x + 500000
                and s.end.y == v.y + 1920000
                for s in f.definition.shapes
            )
            operations.append(
                dict(
                    op="pad_move",
                    id=f.id.value,
                    number=pad.number,
                    at=dest,
                    shift_marker=marker,
                    follow=a.get("follow", True),
                )
            )
        if not operations:
            return dict(changed=False, pitch_mm=pitch, refs=refs)
        a = dict(a, operations=operations)
        name = "pcb_live_edit"
    check(name == "pcb_live_edit", "Unknown operation")

    def mm(n):
        check(type(n) in (int, float) and 0.000001 <= n <= 500, "Invalid dimension")
        return round(n * 1e6)

    def point(v):
        check(
            isinstance(v, list)
            and len(v) == 2
            and all(type(n) in (int, float) and abs(n) <= 2000 for n in v),
            "Invalid point",
        )
        return Vector2.from_xy_mm(*v)

    def string(v):
        check(
            isinstance(v, str)
            and 0 < len(v.strip()) <= 512
            and all(ord(c) >= 32 for c in v),
            "Invalid string",
        )
        return v

    def setlayer(x, l):
        layer = b.get_layer_by_name(string(l))
        check(layer in b.get_enabled_layers(), "Layer disabled or unknown")
        check(
            isinstance(x, (Track, ArcTrack, BoardSegment, BoardText)),
            "Unsupported layer change",
        )
        check(
            l.endswith(".Cu") == isinstance(x, (Track, ArcTrack)),
            "Use copper for tracks, non-copper for graphics",
        )
        x.layer = layer

    def key(v):
        return (v.x, v.y)

    def same(v, w):
        return key(v) == key(w)

    update = {}
    create = []
    remove = {}
    moves = {}
    ops = a["operations"]
    check(isinstance(ops, list) and 1 <= len(ops) <= 100, "Invalid batch")
    refs = {x.reference_field.text.value.casefold() for x in items if isinstance(x, FP)}
    for o in ops:
        op = o["op"]
        req = set(actions[op].split())
        check(
            req <= o.keys()
            and not set(o)
            - req
            - {"op"}
            - ({"shift_marker"} if op == "pad_move" else set())
            - ({"follow"} if op in ("move", "rotate", "pad_move") else set()),
            "Wrong fields for " + op,
        )
        if "id" in req:
            uid = o["id"]
            x = byid[uid]
            check(
                uid not in remove and (not x.locked or op == "lock"),
                "Deleted or locked",
            )
            if op == "delete":
                check(uid not in update, "Cannot change and delete same item")
                remove[uid] = x
                continue
            if op == "duplicate":
                ref = string(o["ref"])
                check(
                    isinstance(x, FP) and ref.casefold() not in refs,
                    "Expected unique new reference",
                )
                refs.add(ref.casefold())
                x = x.clone()
                x.reference_field.text.value = ref
                for child in x.definition.items:
                    if hasattr(child, "id"):
                        child.id.value = str(uuid.uuid4())
                x.position = point(o["at"])
                create.append(x)
                continue
            update[uid] = x
        else:
            x = {"track": Track, "via": Via, "line": BoardSegment, "label": BoardText}[
                op
            ]()
            create.append(x)
            if "net" in o:
                x.net = nets[string(o["net"])]
        if op in ("move", "rotate", "pad_move"):
            check(isinstance(x, (FP, BoardText, Via)), "Unsupported target")

            def anchors():
                if isinstance(x, FP):
                    return [(p.net.name, p.position) for p in x.definition.pads]
                if isinstance(x, Via):
                    return [(x.net.name, x.position)]
                return []

            old = anchors()
            if op == "pad_move":
                check(isinstance(x, FP), "Expected footprint")
                (pad,) = [
                    p for p in x.definition.pads if p.number == string(o["number"])
                ]
                dest = point(o["at"])
                check(
                    not pad.locked
                    and not any(
                        p.number != pad.number and same(p.position, dest)
                        for p in x.definition.pads
                    ),
                    "Pad locked or destination occupied",
                )
                if o.get("shift_marker", False):
                    (line,) = [
                        s
                        for s in x.definition.shapes
                        if isinstance(s, BoardSegment)
                        and s.layer == BoardLayer.BL_F_SilkS
                        and key(s.start)
                        == (pad.position.x - 500000, pad.position.y + 1920000)
                        and key(s.end)
                        == (pad.position.x + 500000, pad.position.y + 1920000)
                    ]
                    line.move(dest - pad.position)
                pad.position = dest
            elif op == "move":
                x.position = point(o["at"])
            else:
                check(
                    isinstance(x, FP) and abs(o["angle"]) <= 360,
                    "Expected footprint and absolute angle",
                )
                x.orientation = Angle.from_degrees(o["angle"])
            if o.get("follow", True):
                for (net, v), (_, w) in zip(old, anchors()):
                    if net and not same(v, w):
                        check(
                            (net, key(v)) not in moves
                            and (net, key(v))
                            not in [(n, key(p)) for (n, _), p in moves.items()],
                            "Split overlapping moves into separate batches",
                        )
                        moves[net, key(v)] = w
        if op == "lock":
            check(type(o["locked"]) == bool, "Expected boolean")
            x.locked = o["locked"]
        if op == "value":
            check(isinstance(x, FP), "Expected footprint")
            x.value_field.text.value = string(o["value"])
        if op in ("text", "label"):
            check(isinstance(x, BoardText), "Expected text")
            x.value = string(o["text"])
            if op == "label":
                x.position = point(o["at"])
                x.attributes.size = point([1, 1])
                x.attributes.stroke_width = 150000
        if op == "via":
            x.position = point(o["at"])
            check(o["diameter"] > o["drill"], "Invalid via")
            x.diameter = mm(o["diameter"])
            x.drill_diameter = mm(o["drill"])
        if "layer" in o:
            setlayer(x, o["layer"])
        if "start" in o:
            check(isinstance(x, (Track, BoardSegment)), "Expected straight segment")
            x.start = point(o["start"])
            x.end = point(o["end"])
            check(not same(x.start, x.end), "Zero length")
        if "width" in o:
            if isinstance(x, BoardSegment):
                x.attributes.stroke.width = mm(o["width"])
            else:
                check(isinstance(x, (Track, ArcTrack)), "Expected track")
                x.width = mm(o["width"])
    for t in items:
        if not isinstance(t, (Track, ArcTrack)) or t.id.value in remove:
            continue
        for f in ("start", "end"):
            dest = moves.get((t.net.name, key(getattr(t, f))))
            if dest is not None:
                check(
                    not t.locked and isinstance(t, Track),
                    "Locked or curved track at pad",
                )
                setattr(t, f, dest)
                update[t.id.value] = t
        if t.id.value in update:
            check(not same(t.start, t.end), "Collapsed track")
    plan = dict(
        update=list(map(describe, update.values())),
        create=list(map(describe, create)),
        delete=list(remove),
    )
    if a.get("preview", True) is not False:
        return dict(preview=True, changes=plan)
    check(snap()[1] == rev, "Board changed while planning")
    commit = b.begin_commit()
    try:
        if remove:
            b.remove_items(list(remove.values()))
        if update:
            check(
                len(b.update_items(list(update.values()))) == len(update),
                "Incomplete update",
            )
        if create:
            check(len(b.create_items(create)) == len(create), "Incomplete creation")
        b.push_commit(commit, "PCB edits via MCP")
    except Exception:
        b.drop_commit(commit)
        raise
    return dict(
        committed=True,
        saved=False,
        planned=plan,
        verify="Read board and run DRC before saving",
    )


def selftest():
    import tempfile

    sys.path.insert(0, str(runtime))
    from check_ipc import KiCad

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_folder import test_folder

    with test_folder() as folder:
        root = Path(folder)
        for key in ["CONFIG", "CACHE", "DOCUMENTS"]:
            d = root / key / "11.0"
            d.mkdir(parents=True)
            os.environ["KICAD_" + key + "_HOME"] = str(d.parent)
        src = root / "MCPTest.kicad_pcb"
        src.with_suffix(".kicad_pro").write_text("{}")
        src.write_text(
            '(kicad_pcb(version 20240108)(generator pcbnew)(general(thickness 1.6))(paper "A4")(net 0 "")(net 1 "VCC")(footprint "Test:Port"(layer "F.Cu")(uuid "'
            + str(uuid.uuid4())
            + '")(at 10 10)(property "Reference" "J1" (at 0 -2)(layer "F.SilkS")(effects(font(size 1 1))))(pad "2" thru_hole circle(at 0 5.08)(size 2 2)(drill 1)(layers "*.Cu" "*.Mask")(net 1 "VCC"))(pad "1" thru_hole rect(at 0 0)(size 2 2)(drill 1)(layers "*.Cu" "*.Mask")(net 1 "VCC")))(segment(start 10 10)(end 15 10)(width 0.5)(layer "B.Cu")(net 1)))'
        )
        with KiCad(
            headless=True, kicad_cli_path=str(cli), file_path=str(src), timeout_ms=14000
        ) as k:

            def call(op, **kw):
                return worker("pcb_live_" + op, kw, k)

            (path,) = call("status")["boards"]
            check(Path(path).resolve() == src.resolve(), "Unexpected test board")

            def read():
                return call("read", path=path)

            initial = read()
            (fp,) = [x for x in initial["items"] if x.get("ref") == "J1"]
            args = dict(
                path=path,
                revision=initial["revision"],
                operations=[dict(op="move", id=fp["id"], at=[9, 10])],
            )
            check(
                len(call("edit", **args)["changes"]["update"]) == 2,
                "Trace not included",
            )
            check(read()["revision"] == initial["revision"], "Unstable revision")
            call("edit", **args, preview=False)
            after = read()
            check(
                any(
                    x.get("ref") == "J1" and x["at"] == [9, 10] for x in after["items"]
                ),
                "Move failed",
            )
            check(
                any(
                    x.get("start") == [9, 10] or x.get("end") == [9, 10]
                    for x in after["items"]
                ),
                "Track failed",
            )
            pitch_args = dict(
                path=path, revision=after["revision"], refs=["J1"], pitch_mm=6.35
            )
            check(call("pitch", **pitch_args)["preview"], "Pitch preview failed")
            call("pitch", preview=False, **pitch_args)
            after = read()
            (fp,) = [x for x in after["items"] if x.get("ref") == "J1"]
            check(
                any(p["number"] == "2" and p["at"] == [9, 16.35] for p in fp["pads"]),
                "Pitch edit failed",
            )
            call(
                "save",
                path=path,
                revision=after["revision"],
                save_all_current_changes=True,
            )
        print("Isolated KiCad PCB test passed.")


if __name__ == "__main__" and sys.argv[1:] == ["--test-pcb"]:
    selftest()
    sys.exit(0)
if __name__ == "__main__" and sys.argv[1:] == ["--pcb-worker"]:
    sys.path.insert(0, str(runtime))
    from check_ipc import KiCad

    try:
        req = json.load(sys.stdin)
        with KiCad(timeout_ms=10000) as k:
            print(json.dumps(worker(req["name"], req["arguments"], k)))
    except Exception as e:
        print(type(e).__name__, str(e)[:600])
        sys.exit(1)
    sys.exit(0)

windows = {
    "project": ("kicad.exe", {".kicad_pro"}),
    "schematic": ("eeschema.exe", {".kicad_sch"}),
    "pcb": ("pcbnew.exe", {".kicad_pcb"}),
    "gerbview": (
        "gerbview.exe",
        {
            ".gbr",
            ".ger",
            ".pho",
            ".gbrjob",
            ".gbl",
            ".gtl",
            ".gbs",
            ".gts",
            ".gto",
            ".gbo",
            ".gtp",
            ".gbp",
            ".gko",
            ".gm1",
            ".drl",
            ".xln",
        }
        | {".g%d" % i for i in range(1, 33)},
    ),
    "drawing_sheet": ("pl_editor.exe", {".kicad_wks"}),
    "calculator": ("pcb_calculator.exe", set()),
}
register(
    "kicad_open_window",
    "Open a visible installed KiCad application, optionally with existing local files. GerbView accepts Gerber and drill files, not SVG/PDF. Use files=[] for an empty window. Avoid duplicates for already open projects, PCBs or sheets. preview=true validates without launching.",
    dict(
        window=choices(*windows),
        files=dict(type="array", items=txt, maxItems=32),
        preview=boolean,
    ),
    ["window"],
)


def open_window(a):
    import time

    check(set(a) <= {"window", "files", "preview"}, "Unknown option")
    key = a["window"]
    app, extensions = windows[key]
    files = a.get("files", [])
    check(
        type(files) == list and len(files) <= (32 if key == "gerbview" else 1),
        "Wrong number of files",
    )
    paths = []
    for file in files:
        p = Path(file)
        check(
            p.is_absolute()
            and re.fullmatch("[A-Za-z]:", p.drive)
            and ":" not in file[2:],
            "Local absolute paths required",
        )
        p = p.resolve(strict=True)
        check(
            re.fullmatch("[A-Za-z]:", p.drive)
            and p.is_file()
            and p.suffix.lower() in extensions,
            "Unsupported document for this viewer",
        )
        paths.append(str(p))
    check(len(set(paths)) == len(paths), "Duplicate file")
    if any(p.lower().endswith(".gbrjob") for p in paths):
        check(len(paths) == 1, "Open a job separately")
    exe = cli.with_name(app)
    check(exe.is_file(), "Application not installed")
    result = dict(window=key, files=paths)
    if a.get("preview", False) is not False:
        return json.dumps(dict(result, preview=True))
    env = os.environ.copy()
    proc = subprocess.Popen(
        [str(exe), *paths],
        cwd=str(exe.parent),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )
    time.sleep(1.4)
    check(proc.poll() in (None, 0), "Application exited with an error")
    return json.dumps(dict(result, launched=True, process_running=proc.poll() is None))


def run(name, args):
    if name == "kicad_open_window":
        return open_window(args)
    if name == "pcb_film":
        return film(args)
    if name == "pcb_film_wizard" and (
        args["step"] == "options" or args.get("source") == "saved"
    ):
        return json.dumps(wizard(args))
    if name.startswith("lib_file_"):
        return json.dumps(lib_file(name, args))
    if name.startswith(("pcb_live_", "lib_")) or name == "pcb_film_wizard":
        python = Path(sys.executable)
        p = subprocess.run(
            [
                str(python),
                "-I",
                "-X",
                "utf8",
                str(Path(__file__).resolve()),
                "--pcb-worker",
            ],
            input=json.dumps(dict(name=name, arguments=args)).encode(),
            capture_output=True,
            timeout=145,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        output = p.stdout.decode("utf8", "replace").strip()
        check(p.returncode == 0, output or p.stderr.decode("utf8", "replace")[-700:])
        return output

    if name in live_names:
        if name in ("ipc_status", "ipc_selftest") and args:
            raise ValueError("No arguments accepted")
        python = Path(sys.executable)
        script = runtime / "live_edit.py"
        if name == "ipc_selftest":
            script = script.with_name("selftest.py")
        data = json.dumps(dict(name=name, arguments=args)).encode()
        try:
            p = subprocess.run(
                [str(python), "-I", "-X", "utf8", str(script)],
                input=data,
                capture_output=True,
                timeout=90,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(
                "IPC timeout. Check current editor state before retrying."
            )
        output = (p.stdout + p.stderr).decode("utf8", "replace").strip()
        if p.returncode:
            raise RuntimeError(output or "IPC query failed")
        return output

    command, ext, _ = ops[name]
    params = [str(cli), *command.split()]
    if ext:
        raw = Path(args["path"])
        if not raw.is_absolute() or raw.drive.startswith(chr(92)):
            raise ValueError("Local absolute path required")
        src = raw.resolve(strict=True)
        if not src.is_file() or src.suffix.lower() != ".kicad_" + command[:3]:
            raise ValueError("Wrong KiCad file type")
        folder = src.parent / ("KiCad-" + name + "-" + uuid.uuid4().hex[:12])
        folder.mkdir()
        out = folder if ext == "dir" else folder / (src.stem + "." + ext)
        params += ["-o", str(out), str(src)]
    p = subprocess.run(
        params,
        capture_output=True,
        timeout=150,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if p.returncode:
        raise RuntimeError((p.stderr + p.stdout).decode("utf8", "replace")[-3000:])
    if not ext:
        return p.stdout.decode().strip()
    if not out.exists() or not any(folder.iterdir()):
        raise RuntimeError("Missing output")
    return str(out) + (
        "\n" + out.read_text(encoding="utf8", errors="replace")[:24000]
        if ext == "txt"
        else ""
    )


def respond(i, **body):
    print(json.dumps(dict(jsonrpc="2.0", id=i, **body)), flush=True)


for line in sys.stdin.buffer:
    i = None
    try:
        msg = json.loads(line)
        if "id" not in msg:
            continue
        i = msg["id"]
        m = msg.get("method")
        a = msg.get("params") or {}
        if m == "initialize":
            v = a.get("protocolVersion")
            result = dict(
                protocolVersion=v
                if v in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
                else "2025-11-25",
                capabilities={"tools": {}},
                serverInfo=dict(name="kicad-local", version="1.6.0"),
            )
        elif m == "ping":
            result = {}
        elif m == "tools/list":
            result = {"tools": tools}
        elif m == "tools/call":
            try:
                name = a["name"]
                args = a.get("arguments", {})
                schema = next(t["inputSchema"] for t in tools if t["name"] == name)
                from jsonschema import Draft202012Validator

                Draft202012Validator(schema).validate(args)
                value = run(name, args)
                failed = False
            except Exception as e:
                value = str(e)
                failed = True
            result = dict(content=[dict(type="text", text=value)], isError=failed)
        else:
            respond(i, error=dict(code=-32601, message="Unknown method"))
            continue
        respond(i, result=result)
    except Exception as e:
        respond(i, error=dict(code=-32600, message=str(e)))
