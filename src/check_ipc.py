import sys, pathlib, json, re, math, hashlib

root = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent / ".bindings"))
from kipy import KiCad
from kipy.kicad import DocumentType
from kipy.schematic import Schematic
from kipy.schematic_types import (
    SchematicLine,
    SchematicLineType,
    SchematicSymbolInstance,
    Junction,
    LocalLabel,
    SchematicSymbolOrientation,
)
from kipy.geometry import Vector2
from google.protobuf.json_format import MessageToDict


def xy(v):
    return [v.x / 1e6, v.y / 1e6]


def obj(x):
    d = dict(id=x.id.value, kind=type(x).__name__)
    if isinstance(x, SchematicLine):
        d.update(start=xy(x.start), end=xy(x.end), kind=SchematicLineType.Name(x.type))
    else:
        d["at"] = xy(x.position)
    if isinstance(x, SchematicSymbolInstance):
        lib = x.proto.lib_id
        if not lib.entry_name:
            lib = x.proto.definition.id
        d.update(
            ref=x.reference,
            value=x.value,
            footprint=x.footprint_field.text.value,
            library=lib.library_nickname + ":" + lib.entry_name,
            unit=x.unit,
            transform=MessageToDict(x.proto.transform),
        )
    elif hasattr(x, "text"):
        d["text"] = x.text.value
    if getattr(x, "locked", False):
        d["locked"] = True
    return d


def snapshot(s):
    items = [*s.get_symbols(), *s.get_lines(), *s.get_junctions(), *s.get_labels()]
    items.sort(key=lambda x: x.id.value)
    digest = hashlib.sha256()
    for i in items:
        digest.update(i.proto.SerializeToString(deterministic=True))
    return items, digest.hexdigest()


def documents(k):
    return k.get_open_documents(DocumentType.DOCTYPE_SCHEMATIC)


def target(doc):
    return dict(
        project=doc.project.name,
        path=doc.project.path,
        sheet=doc.sheet_path.path_human_readable or "/",
    )


def status(k):
    result = {"version": str(k.get_version()), "schematics": []}
    for doc in documents(k):
        s = Schematic(k._client, doc)
        entry = target(doc)
        result["schematics"].append(entry)
        try:
            items, rev = snapshot(s)
            entry.update(
                revision=rev,
                items=len(items),
                symbols=[
                    obj(x) for x in items if isinstance(x, SchematicSymbolInstance)
                ][:70],
            )
            entry["modified"] = s.is_document_modified()
            entry["nets"] = [
                dict(name=x.name, items=sum(len(sh.items) for sh in x.sheets))
                for x in s.get_netlist()
            ][:60]
        except Exception as e:
            entry["read_error"] = str(e)
    return result


if __name__ == "__main__":
    sys.path.insert(0, str(root))
    import live_edit

    k = KiCad(timeout_ms=6000)
    result = status(k)
    for doc in result["schematics"]:
        if "revision" in doc:
            data = live_edit.run(k, "sch_live_read", doc)
            doc["geometry"] = [x for x in data["items"] if "ref" not in x][:45]
    print(json.dumps(result, ensure_ascii=False))
