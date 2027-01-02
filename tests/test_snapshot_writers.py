"""Materialize captions after imported helpers append to borrowed containers."""

from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_linked_accumulators import FILES, FRAME, LANGUAGE, OPEN, PANEL, SOURCES, TEXT
from tests.test_review_contract import record


WRITER = "art/brush.py"
PYTHON = {
    **FILES,
    FRAME: "from brush import put\n" + FILES[FRAME].replace("brush.append(tone)", "put(brush, tone)"),
    WRITER: "def put(dst, value):\n    dst.append(value)\n",
}


def typed(ext):
    return {"art/board."+ext:'import {paint} from "./panel";\nimport {put as write} from "./brush";\n'
            'export function draw(tone:string):void { const a:string[] = []; write(a, tone);'
            ' const saved = a.join(""); paint(saved); }',
            "art/panel."+ext:'export function paint(title:string):void { emit(title); }',
            "art/brush."+ext:'export function put(dst:string[], value:string):void { dst.push("accent");dst.push(value); }'}


class SnapshotWriters(TestCase):
    def test_typed_sibling_imports_with_a_renamed_writer(self):
        for ext in ("ts","tsx","ets"):
            panel,board = "art/panel."+ext,"art/board."+ext
            files = typed(ext)
            self.check(files,"parameter-component","present",panel)
            files[board] = files[board].replace("write(a, tone)",'write(a, "gold")')
            self.check(files,"literal-only","absent",panel)

    def check(self, files, source, variation, panel=PANEL):
        for fact, base, queue, expected in (
            (SOURCES, TEXT, "argument-inputs", source),
            (LANGUAGE, OPEN, "argument-language", variation),
        ):
            with self.subTest(panel=panel, fact=fact, expected=expected):
                options = dict(base, storage="accumulators", writes="snapshot", linkage="snapshot")
                report = review(None, {path: src.encode() for path, src in files.items()},
                                [record(panel, files[panel], "title")], whole_match=True,
                                facts=fact, contract=options)
                result = report["items"][0]["after"]["facts"][fact]
                self.assertEqual(result["comparison"], expected, result.get("reasons"))
                self.assertEqual(bool(select(report, queue)[0]), expected not in ("literal-only", "absent"))

    def test_imported_append_through_local_alias(self):
        self.check(PYTHON, "parameter-component", "present")
        fixed = PYTHON[FRAME].replace("put(brush, tone)", 'put(brush, "rose")')
        self.check({**PYTHON, FRAME: fixed}, "literal-only", "absent")

    def test_two_writer_parameters_may_share_one_destination(self):
        frame = PYTHON[FRAME].replace("import put", "import pair").replace(
            "put(brush, tone)", "pair(pieces, brush, tone)")
        writer = ('def pair(left, right, value):\n    left.append("gold")\n'
                  '    right.append(value)\n')
        files = {**PYTHON, FRAME: frame, WRITER: writer}
        self.check(files, "parameter-component", "present")
        separate = frame.replace("brush = pieces", 'brush = ["blue"]')
        self.check({**files, FRAME: separate}, "literal-only", "absent")

    def test_nested_writer_across_siblings(self):
        wrapper = ("from tint import stroke\ndef put(dst, value):\n"
                   "    alias = dst\n    stroke(alias, value)\n")
        leaf = "def stroke(pieces, ink):\n    pieces.append(ink)\n"
        self.check({**PYTHON, WRITER: wrapper, "art/tint.py": leaf}, "parameter-component", "present")

    def test_late_append_does_not_change_saved_caption(self):
        frame = PYTHON[FRAME].replace("    put(brush, tone)\n", "").replace(
            "    paint(saved)", "    put(brush, tone)\n    paint(saved)")
        self.check({**PYTHON, FRAME: frame}, "literal-only", "absent")

    def test_missing_and_non_append_writers_stay_queued(self):
        missing = dict(PYTHON)
        del missing[WRITER]
        self.check(missing, "unknown", "unknown")
        self.check({**PYTHON, WRITER: PYTHON[WRITER] + "    dst.reverse()\n"}, "unknown", "unknown")

    def test_javascript_named_writer(self):
        files = {
            "art/board.js": 'import { border } from "./frame"; function draw(shade) { border(shade); }',
            "art/frame.js": '''import { put } from "./brush";
import { paint } from "./panel";
export function border(tone) {
    const parts = ["ink"];
    const brush = parts;
    put(brush, tone);
    const saved = parts.join("");
    paint(saved);
}''',
            "art/brush.js": "export function put(dst, value) { dst.push(value); }",
            "art/panel.js": "export function paint(title) { emit(title); }",
        }
        self.check(files, "parameter-component", "present", "art/panel.js")

    def test_java_same_package_static_writer(self):
        files = {
            "art/Board.java": "package art; class Board { static void draw(String shade) { Frame.border(shade); } }",
            "art/Frame.java": '''package art;
class Frame {
    static void border(String tone) {
        StringBuilder parts = new StringBuilder();
        StringBuilder brush = parts;
        Brush.put(brush, tone);
        String saved = parts.toString();
        Panel.paint(saved);
    }
}''',
            "art/Brush.java": ("package art; class Brush { static void put(StringBuilder dst, String value) "
                               "{ dst.append(value); } }"),
            "art/Panel.java": "package art; class Panel { static void paint(String title) { emit(title); } }",
        }
        self.check(files, "parameter-component", "present", "art/Panel.java")
