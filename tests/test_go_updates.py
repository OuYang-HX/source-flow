"""Inert classroom counter updates. No Go toolchain or source execution."""
from dataclasses import FrozenInstanceError, replace
import json
import unittest

from evaluation.quality import go_updates as panel
from jstring import Inspector
from jstring.go_updates import GoUpdateContract, describe
from jstring.structure import enclosing


_FILE = "paper/page.go"


def _select(source, statement, *, extra=None, view=None):
    view = view or Inspector({_FILE: source, **(extra or {})})
    raw, marker = source.encode(), statement.encode()
    at = raw.rindex(marker)
    node = view.evaluator.exact_node(_FILE, at, at + len(marker))
    if not node:
        raise AssertionError("expected a complete Go selection")
    return view._ensure_flow(), _FILE, node, view._unit(enclosing(node), "go")


def _query(prefix, stmt="pixels++", *, params="", suffix="", header=""):
    source = ("// 绘图\npackage paper\n" + header + "func page(" + params + ") {\n"
              + prefix + "\n" + stmt + "\n" + suffix + "\n}\n")
    return describe(*_select(source, stmt))


def _bounds(lo, hi=None):
    return {"lower": str(lo), "upper": str(lo if hi is None else hi)}


class GoUpdateTests(unittest.TestCase):
    def unknown(self, result):
        self.assertFalse(result["complete"], result)
        self.assertTrue(result["reasons"])
        for key in ("operator", "form", "operationKind", "target", "declaration", "storageType",
                    "storageBits", "before", "mathematical", "stored", "preservation"):
            self.assertIsNone(result[key])
        for key in ("storedIntervals", "evidence", "assumptions"):
            self.assertEqual(result[key], [])

    def test_prefix_state_and_outermost_operation(self):
        fact = _query("var pixels byte = 255\npixels++", "pixels -= 2")
        self.assertEqual((fact["storageType"], fact["storageBits"]), ("uint8", 8))
        self.assertEqual((fact["operator"], fact["form"], fact["operationKind"]), ("-=", "compound", "-"))
        self.assertEqual((fact["before"], fact["mathematical"], fact["stored"]),
                         (_bounds(0), _bounds(-2), _bounds(254)))
        self.assertEqual(fact["preservation"], "none")
        self.assertEqual((fact["target"]["line"], fact["declaration"]["line"]), (6, 4))
        self.assertNotIn("pixels", json.dumps(fact))
        direct = _query("var pixels int8 = 127", "pixels = (pixels + 1) - 1")
        self.assertEqual((direct["mathematical"], direct["stored"]), (_bounds(-129), _bounds(127)))
        # No intermediate loss at the outermost operation for this variant.
        other = _query("var pixels int8 = 127", "pixels = (pixels + 1) + 1")
        self.assertEqual((other["preservation"], other["stored"]), ("all", _bounds(-127)))

    def test_declarations_constant_expressions_and_explicit_blocks(self):
        result = _query("const edge = 1<<7 - 1\nvar pixels int8 = edge", "(pixels)++")
        self.assertEqual(result["stored"], _bounds(-128))
        self.assertEqual((result["target"]["line"], result["target"]["file"]), (6, _FILE))
        self.assertEqual(result["target"]["byteOffset"]["start"], result["byteOffset"]["start"] + 1)
        inner = _query("{\nvar pixels int8 = -128", "pixels--", params="pixels int8", suffix="}")
        self.assertEqual(inner["declaration"]["line"], 5)
        self.assertEqual(inner["stored"], _bounds(127))
        outer = _query("var pixels int8 = 125\n{ pixels := pixels; pixels++ }")
        self.assertEqual(outer["stored"], _bounds(126))
        self.unknown(_query("var pixels uint8 = 1\npixels := uint8(2)"))

    def test_parameter_boxes_are_snapshot_local(self):
        src = "package paper\nfunc page(pixels uint64) {\n pixels++\n}\n"
        args = _select(src, "pixels++")
        slot = args[3].node.child_by_field_name("parameters").named_child(0).child_by_field_name("name")
        full = describe(*args)
        top = 2**64 - 1
        self.assertEqual(full["mathematical"], _bounds(1, top + 1))
        self.assertEqual(full["storedIntervals"], [_bounds(0, top)])
        self.assertEqual(full["assumptions"], [])
        req = GoUpdateContract(_FILE, args[2], ((slot, str(top - 1), str(top)),))
        with self.assertRaises(FrozenInstanceError):
            req.inputs = ()
        answer = describe(*args, contract=req)
        self.assertEqual(answer["storedIntervals"], [_bounds(0), _bounds(top)])
        self.assertEqual(answer["preservation"], "some")
        self.assertTrue(answer["assumptions"])
        changed = replace(req, inputs=((slot, "3", "7"),))
        self.assertEqual(describe(*args, contract=changed)["stored"], _bounds(4, 8))
        answer["evidence"].clear()
        self.assertEqual(describe(*args), full)
        self.assertTrue(describe(*args, contract=req)["evidence"])
        self.unknown(describe(*_select(src, "pixels++"), contract=req))
        for row in ((slot, 1, "2"), (slot, "-0", "1"), (slot, "00", "1"), (slot, "2", "1"),
                    (slot, "0", str(top+1)), (args[2], "0", "1")):
            self.unknown(describe(*args, contract=replace(req, inputs=(row,))))
        self.unknown(describe(*args, contract=replace(req, inputs=req.inputs * 2)))
        self.unknown(describe(*args, contract=replace(req, inputs=())))

    def test_discontinuous_images_and_shared_operands(self):
        squared = _query("", "pixels *= pixels", params="pixels int8")
        self.assertEqual(squared["mathematical"], _bounds(0, 16384))
        self.assertEqual(squared["preservation"], "some")
        actual = {v for r in squared["storedIntervals"] for v in range(int(r["lower"]), int(r["upper"])+1)}
        low = {x*x & 255 for x in range(-128, 128)}
        self.assertEqual(actual, {v-256 if v >= 128 else v for v in low})
        same = _query("", "pixels -= pixels", params="pixels int8")
        self.assertEqual(same["stored"], _bounds(0))
        self.unknown(_query("", "pixels -= pixels", params="pixels int64"))
        different = _query("", "pixels -= width", params="pixels, width int64")
        self.assertEqual(different["mathematical"], _bounds(1-2**64, 2**64-1))
        self.assertEqual(different["preservation"], "some")
        self.unknown(_query("width := pixels", "pixels -= width", params="pixels int64"))

    def test_runtime_and_constant_conversion_rules(self):
        fact = _query("var pixels uint8\nvar span int16 = -1", "pixels = uint8(span)")
        self.assertEqual((fact["operationKind"], fact["mathematical"], fact["stored"]),
                         ("conversion", _bounds(-1), _bounds(255)))
        for rhs in ("uint8(-1)", "uint8(255) + 1", "uint16(2)", "uint8(uint(3))"):
            self.unknown(_query("var pixels uint8", "pixels = " + rhs))
        self.unknown(_query("var pixels uint8", "pixels += 256"))
        self.assertEqual(_query("var pixels int8 = -128", "pixels /= -1")["stored"], _bounds(-128))
        self.assertEqual(_query("var pixels int8 = -11", "pixels %= 3")["stored"], _bounds(-2))
        self.unknown(_query("var pixels int8 = 2", "pixels /= width", params="width int8"))

    def test_package_identity_rechecked_on_updated_snapshot(self):
        src = "package paper\nfunc page() {\n var pixels Count = 255\n pixels += gap\n}\n"
        support = "paper/types.go"
        decl = "package paper\ntype Count uint8\ntype Unit = Count\nconst gap Unit = 2\n"
        files = {_FILE: src, support: decl}
        original = Inspector(files)

        def ask(view):
            return describe(*_select(src, "pixels += gap", view=view))

        first = ask(original)
        self.assertEqual(first["stored"], _bounds(1))
        self.assertIn(support, {point["file"] for point in first["evidence"]})
        self.assertNotIn("Count", json.dumps(first))
        changed = dict(files, **{support: decl.replace("uint8", "uint16")})
        new = ask(original.updated(changed))
        self.assertEqual(new["stored"], _bounds(257))
        self.assertEqual(new, ask(Inspector(changed)))
        self.assertEqual(first, ask(original))
        for alt in (decl.replace("= Count", "Count"), decl.replace("paper", "chart"),
                    "//go:build layout\n\n" + decl, "// +build layout\n\n" + decl):
            self.unknown(ask(original.updated({_FILE: src, support: alt})))

    def test_uncertain_contexts_do_not_export_partial_answers(self):
        for prefix in ("var pixels int", "pixels := 42", "const pixels uint8 = 1", "var pixels uintptr",
                       "var pixels int8\nother := &pixels", "var pixels uint8\npaint()",
                       "var pixels int8\nif pixels < 1 { pixels++ }", "type uint8 = int16\nvar pixels uint8",
                       "var pixels int8\nfor pixels > 1 { pixels-- }", "var pixels int8\n" + "pixels++\n" * 70):
            self.unknown(_query(prefix))
        self.unknown(_query("var pixels byte", suffix="alias := &pixels"))
        self.unknown(_query("var pixels byte", "pixels = width()"))

    def test_registration_and_scorer(self):
        questions, labels = panel.freeze()
        self.assertEqual((len(questions), sum("boundary" in y for y in labels)), (279, 54))
        self.assertEqual(panel.digest(questions), "d53573cb3d41a782357f2e9aa813af3e8b603c43aba3cafe9786fe3f82c9d58a")
        self.assertEqual(panel.digest(labels), "5caa1afe98c6b6f1b11c03d080993ee2fc73c071f48b62dcedce167294fa11e5")
        q, y = next((q, y) for q, y in zip(questions, labels, strict=True)
                    if y.get("preservation") == "some" and y["conditional"])
        fact = panel._request(Inspector(q["sources"]), q)
        self.assertEqual(panel._result(y, fact, q["sources"]), "exact")
        fact["storedIntervals"] = []
        self.assertEqual(panel._result(y, fact, q["sources"]), "wrong-storedIntervals")


if __name__ == "__main__":
    unittest.main()
