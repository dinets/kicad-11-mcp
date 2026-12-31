from pathlib import Path
import sys, os, json, uuid, tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_edit import *
from kipy.kicad import LibraryType


def test():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_folder import test_folder

    with test_folder() as folder:
        d = Path(folder)
        for key, name in [
            ("CONFIG", "settings"),
            ("CACHE", "cache"),
            ("DOCUMENTS", "documents"),
        ]:
            os.environ["KICAD_" + key + "_HOME"] = str(d / name)
            (d / name / "11.0").mkdir(parents=True)
        (d / "settings/11.0/sym-lib-table").write_text("(sym_lib_table (version 7))")
        (d / "sym-lib-table").write_text(
            '(sym_lib_table (version 7)(lib (name "Test")(type "KiCad")(uri "${KIPRJMOD}/Test.kicad_sym")(options "")(descr "")))'
        )
        (d / "Test.kicad_sym").write_text(
            '(kicad_symbol_lib (version 20231120)(generator kicad_symbol_editor)(symbol "Load" (in_bom yes)(on_board yes)(property "Reference" "R" (at 3 1 0)(effects(font(size 1 1))))(property "Value" "Load" (at 3 -1 0)(effects(font(size 1 1))))(symbol "Load_1_1" (rectangle(start -1 2)(end 1 -2)(stroke(width 0.2)(type default))(fill(type none))) (pin passive line(at 0 5 270)(length 3)(name "A"(effects(font(size 1 1))))(number "1"(effects(font(size 1 1)))))(pin passive line(at 0 -5 90)(length 3)(name "B"(effects(font(size 1 1))))(number "2"(effects(font(size 1 1))))))))'
        )
        sch = d / "IPCcheck.kicad_sch"
        (d / "IPCcheck.kicad_pro").write_text("{}")
        sch.write_text(
            f'(kicad_sch(version 20231120)(generator eeschema)(uuid "{uuid.uuid4()}")(paper "A4")(lib_symbols)(sheet_instances(path "/"(page "1"))))'
        )
        with KiCad(
            headless=True,
            kicad_cli_path=os.environ.get(
                "KICAD_CLI",
                str(
                    Path(os.environ.get("ProgramFiles", "C:/Program Files"))
                    / "KiCad/11.0/bin/kicad-cli.exe"
                ),
            ),
            file_path=str(sch),
            timeout_ms=13000,
        ) as k:
            (doc,) = documents(k)
            require(
                Path(doc.project.path).resolve() == d.resolve()
                and doc.project.name == "IPCcheck",
                "Wrong test target",
            )
            s = Schematic(k._client, doc)

            def edit(*ops):
                items, rev = snapshot(s)
                return apply(s, plan(items, list(ops)), "IPC self-test")

            edit(
                dict(op="wire", points=[[10, 10], [20, 10], [30, 10]]),
                dict(op="junction", at=[20, 10]),
                dict(op="wire", points=[[20, 10], [20, 20]]),
                dict(op="label", at=[10, 10], text="TEST"),
            )
            require(
                len(s.get_lines()) == 3
                and any(x.text.value == "TEST" for x in s.get_labels()),
                "Wire check failed",
            )
            k.load_all_libraries(LibraryType.LT_SYMBOL)
            k.wait_for_libraries(LibraryType.LT_SYMBOL, timeout_s=30)
            edit(dict(op="place", ref="R1", library="Test:Load", at=[40, 40]))
            (x,) = s.get_symbols()
            edit(dict(op="move", id=x.id.value, at=[45, 45]))
            edit(dict(op="set", id=x.id.value, value="10k"))
            (y,) = s.get_symbols()
            require(
                y.value == "10k" and xy(y.position) == [45, 45], "Move or set failed"
            )
            s.save()
            require("10k" in sch.read_text(encoding="utf8"), "Save failed")
            edit(dict(op="delete", id=y.id.value))
            require(not s.get_symbols(), "Delete failed")
            return dict(
                version=str(k.get_version()),
                passed=[
                    "wire",
                    "junction",
                    "label",
                    "place",
                    "move",
                    "set",
                    "save",
                    "delete",
                ],
            )


if __name__ == "__main__":
    print(json.dumps(test()))
