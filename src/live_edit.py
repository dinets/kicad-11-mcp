from pathlib import Path
import sys, json, re, math

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_ipc import (
    KiCad,
    Schematic,
    documents,
    target,
    snapshot,
    obj,
    xy,
    Vector2,
    SchematicLine,
    SchematicLineType,
    SchematicSymbolInstance,
    LocalLabel,
    Junction,
    SchematicSymbolOrientation,
)
from kipy.schematic_types import SchematicLabelSpinStyle


def require(test, message):
    if not test:
        raise ValueError(message)


def point(v):
    require(
        isinstance(v, list)
        and len(v) == 2
        and all(
            type(i) in (float, int) and math.isfinite(i) and abs(i) <= 1500 for i in v
        ),
        "Expected [x,y] in mm",
    )
    return Vector2.from_xy_mm(*v)


def string(v):
    require(
        isinstance(v, str)
        and 0 < len(v.strip()) <= 256
        and not any(ord(c) < 32 for c in v),
        "Invalid text",
    )
    return v


def update_fields(x, op):
    if "value" in op:
        x.value = string(op["value"])
    if "footprint" in op:
        x.footprint_field.text.value = string(op["footprint"])


def plan(items, ops):
    require(isinstance(ops, list) and 1 <= len(ops) <= 100, "Expected 1-100 operations")
    refs = {
        x.reference.casefold() for x in items if isinstance(x, SchematicSymbolInstance)
    }
    touched = set()
    segs = {
        tuple(sorted((tuple(xy(x.start)), tuple(xy(x.end)))))
        for x in items
        if isinstance(x, SchematicLine) and x.type == SchematicLineType.SLT_WIRE
    }
    output = []
    for op in ops:
        action = op["op"]
        allowed = {
            "place": "library ref at angle value footprint",
            "set": "id value footprint",
            "move": "id at",
            "wire": "points",
            "junction": "at",
            "label": "at text",
            "delete": "id",
        }
        require(
            action in allowed and not (set(op) - set(allowed[action].split()) - {"op"}),
            "Unsupported operation or parameter",
        )
        if action == "place":
            ref = string(op["ref"])
            require(
                re.fullmatch("[A-Za-z]+[0-9]+", ref) and ref.casefold() not in refs,
                "Invalid or duplicate reference " + ref,
            )
            refs.add(ref.casefold())
            require(
                re.fullmatch("[^:]+:[^:]+", string(op["library"])),
                "Expected Library:Symbol",
            )
            point(op["at"])
            require(op.get("angle", 0) in (0, 90, 180, 270), "Invalid angle")
            for key in ("value", "footprint"):
                if key in op:
                    string(op[key])
            output.append(("place", op))
        elif action in ("set", "move", "delete"):
            matches = [x for x in items if x.id.value == string(op["id"])]
            require(
                len(matches) == 1 and op["id"] not in touched, "Unknown or repeated id"
            )
            touched.add(op["id"])
            x = matches[0]
            require(not getattr(x, "locked", False), "Item locked")
            if action == "delete":
                output.append(("delete", x))
                continue
            require(isinstance(x, SchematicSymbolInstance), "Select a symbol UUID")
            if action == "set":
                require("value" in op or "footprint" in op, "Missing property")
                update_fields(x, op)
            else:
                dest = point(op["at"])
                delta = dest - x.position
                for f in [
                    x.reference_field,
                    x.value_field,
                    x.footprint_field,
                    x.datasheet_field,
                    x.description_field,
                    *x.user_fields,
                ]:
                    f.text.position = f.text.position + delta
                x.position = dest
            output.append(("update", x))
        elif action == "wire":
            pts = [point(v) for v in op["points"]]
            require(2 <= len(pts) <= 64, "Expected 2-64 wire vertices")
            for a, b in zip(pts, pts[1:]):
                key = tuple(sorted((tuple(xy(a)), tuple(xy(b)))))
                require(a != b and key not in segs, "Zero length or duplicate wire")
                segs.add(key)
                x = SchematicLine()
                x.type = SchematicLineType.SLT_WIRE
                x.start = a
                x.end = b
                output.append(("create", x))
        else:
            x = Junction() if action == "junction" else LocalLabel()
            x.position = point(op["at"])
            if action == "label":
                x.spin_style = SchematicLabelSpinStyle.SLSS_RIGHT
                x.text.value = string(op["text"])
                x.text.proto.attributes.size.CopyFrom(point([1.27, 1.27]).proto)
            output.append(("create", x))
    require(len(output) <= 150, "Too many items")
    return output


def apply(s, steps, message):
    changed = []
    commit = s.begin_commit()
    try:
        for action, x in steps:
            if action == "delete":
                s.remove_items([x])
                changed.append({"deleted": x.id.value})
                continue
            if action == "place":
                o = x
                x = s.place_symbol_from_library(
                    o["library"],
                    point(o["at"]),
                    reference=o["ref"],
                    orientation=SchematicSymbolOrientation.Value(
                        "SSO_" + str(o.get("angle", 0))
                    ),
                )
                require(x.reference == o["ref"], "Unexpected reference")
                if "value" in o or "footprint" in o:
                    update_fields(x, o)
                    (x,) = s.update_items([x])
            elif action == "create":
                (x,) = s.create_items([x])
            else:
                (x,) = s.update_items([x])
            changed.append(obj(x))
        s.push_commit(commit, message)
    except Exception as failure:
        try:
            s.drop_commit(commit)
        except Exception as rollback:
            raise RuntimeError(
                f"{failure}. Commit state unknown. Inspect editor before retrying: {rollback}"
            ) from failure
        raise
    return {"committed": True, "saved": False, "changes": changed}


def run(k, name, a):
    if name == "ipc_status":
        from check_ipc import status

        return status(k)
    require(name in ("sch_live_read", "sch_live_edit", "sch_live_save"), "Unknown tool")
    matches = [
        d
        for d in documents(k)
        if all(target(d)[key] == a[key] for key in ("project", "path", "sheet"))
    ]
    require(len(matches) == 1, "Active project or sheet changed. Refresh ipc_status.")
    s = Schematic(k._client, matches[0])
    items, rev = snapshot(s)
    if name == "sch_live_read":
        start = a.get("offset", 0)
        require(type(start) == int and start >= 0, "Invalid offset")
        return dict(
            target=target(matches[0]),
            revision=rev,
            modified=s.is_document_modified(),
            total=len(items),
            items=[obj(x) for x in items[start : start + 100]],
            nets=[
                dict(
                    name=n.name,
                    ids=[i.value for sheet in n.sheets for i in sheet.items][:200],
                )
                for n in s.get_netlist()
            ][:120],
        )
    require(a["revision"] == rev, "Sheet changed. Read it again before editing.")
    if name == "sch_live_save":
        require(a.get("save_all_current_changes") is True, "Explicit save required")
        s.save()
        return {"saved": not s.is_document_modified()}
    steps = plan(items, a["operations"])
    if a.get("preview", True) is not False:
        return {
            "preview": True,
            "steps": [(op, x if op == "place" else obj(x)) for op, x in steps],
        }
    return apply(s, steps, string(a.get("message", "Edit schematic via MCP")))


if __name__ == "__main__":
    try:
        req = json.load(sys.stdin)
        k = KiCad(timeout_ms=8000)
        try:
            print(json.dumps(run(k, req["name"], req["arguments"]), ensure_ascii=False))
        finally:
            k.close()
    except Exception as e:
        print(type(e).__name__ + ": " + str(e))
        sys.exit(1)
