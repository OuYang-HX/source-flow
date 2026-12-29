"""Java declaration snapshots, never compiled, loaded or executed."""
from copy import deepcopy
import json
import unittest

from evaluation.quality import serial_fields as trial
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.serial_fields import describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


FILE = "Canvas.java"
MARK = " implements java.io.Serializable"
COLOR = "final class Palette {}"


def _page(fields="", rest="", *, marker=MARK):
    return "public final class Canvas" + marker + " {\n" + fields + "\n}\n" + rest


def _select(source, spelling="Canvas", extra=None):
    view = Inspector({FILE: source, **(extra or {})})
    ev = view.evaluator
    start = source.encode().index(spelling.encode())
    name = ev.exact_node(FILE, start, start + len(spelling.encode()))
    assert name is not None, ev.source_error(FILE)
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, FILE, name, view._unit(enclosing(name), "java")


class SerialFields(unittest.TestCase):
    def unknown(self, result):
        self.assertIs(result["complete"], False)
        self.assertTrue(result["reasons"])
        self.assertEqual(result, dict(complete=False, kind="unknown", evidence=[],
                                      reasons=result["reasons"], assumptions=[]))

    def test_direct_fields_and_ignored_initializers(self):
        for storage, expected in (("", "nonserializable-member"), ("static ", "supported-members"),
                                  ("transient ", "supported-members")):
            src = _page(f"private {storage}final Palette colors = new Palette();", COLOR)
            result = describe(*_select(src))
            self.assertEqual(result["status"], expected)
            self.assertEqual(result["evidence"][1]["storage"], storage.strip() or "default")
            self.assertEqual(result["evidence"][1]["target"]["byteOffset"]["start"], src.rindex("Palette"))
            self.assertEqual(len(result["evidence"]), 2 if storage else 3)

    def test_shared_nested_leaf_order_positions_and_redaction(self):
        src = ("// 页面\n" + COLOR + "\nfinal class Border" + MARK +
               " { final Palette brush = new Palette(); }\n" +
               _page("final Border top = new Border();\nfinal Border left = new Border();"))
        result = describe(*_select(src))
        self.assertEqual(result["status"], "nonserializable-member")
        names = []
        for record in result["evidence"]:
            start, end = (record["byteOffset"][key] for key in ("start", "end"))
            names.append(src.encode()[start:end].decode())
            self.assertEqual(record["line"], src.encode()[:start].count(b"\n") + 1)
        self.assertEqual(names, ["Palette", "Border", "brush", "Canvas", "top", "left"])
        self.assertEqual(result["evidence"][0]["serializable"], False)
        self.assertEqual(result["byteOffset"], result["evidence"][3]["byteOffset"])
        for name in ("Palette", "Border", "brush", "页面"):
            self.assertNotIn(name, json.dumps(result, ensure_ascii=False))

    def test_direct_scalars_and_import(self):
        src = ("import java.io.Serializable;\n" +
               _page('final int width = 42; final boolean ready = true; final String label = "Monochrome";',
                     marker=" implements Serializable"))
        result = describe(*_select(src))
        self.assertEqual(result["status"], "supported-members")
        self.assertEqual([e["valueKind"] for e in result["evidence"][1:]], ["primitive", "primitive", "string"])
        self.assertNotIn("Monochrome", json.dumps(result))

    def test_open_bindings_customization_and_mutation(self):
        for source in (_page(marker=" implements Serializable"), _page(marker=""),
                       _page("Palette p = new Palette();", COLOR), _page("final Palette p = new Palette();"),
                       _page("final Palette p = null;", COLOR), _page("final Object p = new Palette();", COLOR),
                       _page("private Object writeReplace() { return null; }"),
                       _page("private static final int serialPersistentFields = 0;"),
                       _page("final int height = 1; final int height = 2;"),
                       _page(rest="final class String {}"), _page(rest="final class java {}"),
                       _page("final int width = 3;", marker=" extends Shape" + MARK)):
            with self.subTest(source=source):
                self.unknown(describe(*_select(source)))

    def test_cycle_through_excluded_members_still_unknown(self):
        source = _page("final Palette p = new Palette();",
                       "final class Palette { transient final Canvas owner = new Canvas(); }")
        self.unknown(describe(*_select(source)))

    def test_wrong_position_and_other_snapshot(self):
        source = _page("final int width = 8;")
        flow, file, node, unit = _select(source)
        self.unknown(describe(*_select(source, "width")))
        self.unknown(describe(flow, file, _select(source)[2], unit))
        self.unknown(describe(*_select(source, extra={"Palette.java": COLOR})))
        self.unknown(describe(flow, file, node, None))

    def test_field_budget(self):
        fields = "".join(f"final int w{i} = 0;" for i in range(16))
        self.assertTrue(describe(*_select(_page(fields)))["complete"])
        self.unknown(describe(*_select(_page(fields + "final int extra = 3;"))))
        rest = "".join(f"final class Shape{i} {{{fields}}}" for i in range(8))
        self.unknown(describe(*_select(_page("final int value = 0;", rest))))

    def test_registration_and_scoring_controls(self):
        inputs, labels = trial.freeze()
        self.assertEqual((trial.digest(inputs), trial.digest(labels)), (trial.INPUTS, trial.LABELS))
        self.assertEqual(trial.summary(inputs, labels)["expected"],
                         {"nonserializable-member": 65, "supported-members": 63, "unknown": 46})
        expected = next(item["expected"] for item in labels if item["expected"])
        changed = deepcopy(expected)
        changed["evidence"][0]["line"] += 1
        self.assertEqual(trial.project(expected, dict(answer=changed)), "evidence-mismatch")
        self.assertEqual(trial.project(None, dict(answer=expected)), "unexpected")
        with self.assertRaises(ValueError):
            trial.score(labels, dict(inputs=trial.INPUTS, rows=[]))


if __name__ == "__main__":
    unittest.main()
