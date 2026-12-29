"""Explicit document checks on small, inert layout and table modules."""
from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.architecture import Architecture
from jstring.callers import Callers


def _document(scope, kind, **fields):
    return dict(version=1, snapshot=scope.snapshot, kind=kind, **fields)


def _at(sources, file, declaration):
    source, body = sources[file].encode(), declaration.encode()
    start = source.index(body)
    return file, start, start + len(body)


class ArchitectureTests(unittest.TestCase):
    def assertUnknown(self, answer):
        self.assertEqual(answer["status"], "unknown")
        self.assertFalse(answer["complete"])
        self.assertTrue(answer["reasons"])
        self.assertIsNone(answer["observed"])

    def test_no_default_document_and_no_guessed_roles(self):
        scope = Architecture(Inspector({"layout.py": "def read(): return 2\n"}))
        doc = _document(scope, "dependencies", source="layout.py", allowed=[])
        for invalid in (None, {}, [], {"kind": "dependencies"}, dict(doc, version=True),
                        dict(doc, snapshot=None), dict(doc, kind="other"), dict(doc, undocumented=True),
                        dict(doc, source="missing.py"), dict(doc, allowed=None), dict(doc, allowed=["layout.py"])):
            with self.subTest(invalid=invalid):
                answer = scope.describe(invalid)
                self.assertUnknown(answer)
                self.assertEqual(answer["modules"] + answer["sites"] + answer["definitions"], [])
        self.assertEqual(scope.describe(doc)["status"], "conforms")

    def test_document_is_tied_to_bytes_even_with_same_spans(self):
        sources = {"view.py": "def draw(): return 2\n", "size.py": "def width(): return 3\n"}
        view = Inspector(sources)
        scope = Architecture(view)
        doc = _document(scope, "dependencies", source="view.py", allowed=[])
        changed = Architecture(view.updated(dict(sources, **{"size.py": "def width(): return 4\n"})))
        self.assertNotEqual(scope.snapshot, changed.snapshot)
        self.assertUnknown(changed.describe(doc))
        reverse = Architecture(Inspector(dict(reversed(sources.items()))))
        self.assertEqual(scope.snapshot, reverse.snapshot)
        self.assertEqual(scope.describe(doc), reverse.describe(doc))

    def test_distinct_layer_labels_and_closed_interval(self):
        files = {"pane.py": "def x(): return 2\n", "line.py": "def w(): return 4\n",
                 "tones.py": "def ink(): return 8\n"}
        scope = Architecture(Inspector(files))
        tiers = {"pane.py": 0, "line.py": 70, "tones.py": "utility"}
        doc = _document(scope, "layer-count", layers=tiers, minimum=2, maximum=2)
        self.assertEqual(scope.describe(doc)["observed"], 2)
        self.assertEqual(scope.describe(doc)["status"], "conforms")
        self.assertEqual(scope.describe(dict(doc, minimum=3, maximum=4))["status"], "deviation")
        self.assertEqual(scope.describe(dict(doc, minimum=0, maximum=1))["status"], "deviation")
        for bad in (dict(doc, minimum=True), dict(doc, minimum=3), dict(doc, layers={}),
                    dict(doc, layers={**tiers, "line.py": -1}), dict(doc, layers={**tiers, "line.py": False})):
            self.assertUnknown(scope.describe(bad))

    def test_reuse_inspectors_index_and_return_detached_evidence(self):
        files = {"panel.py": "from book import get\ndef span(n): return get(n)\n",
                 "book.py": "def get(n): return n\n"}
        view = Inspector(files)
        view.at_position("book.py", 1, 20, facts="callers")
        scope = Architecture(view)
        doc = _document(scope, "dependencies", source="panel.py", allowed=[])
        with patch.object(Callers, "_build", side_effect=AssertionError("rebuilt existing call index")):
            first = scope.describe(doc)
        self.assertEqual(first["status"], "deviation")
        self.assertTrue(first["complete"])
        first["sites"][0]["target"].clear()
        first["modules"].clear()
        again = scope.describe(doc)
        self.assertEqual(again["sites"][0]["target"]["file"], "book.py")
        self.assertEqual(len(again["modules"]), 2)
        self.assertEqual(scope.describe(dict(doc, allowed=["book.py"]))["status"], "conforms")
        self.assertUnknown(scope.describe(dict(doc, allowed=["book.py", "book.py"])))

    def test_placement_requires_an_explicit_partition(self):
        files = {"unit.py": "def pitch(): return 9\n", "zone.py": "def y(): return 1\n"}
        scope = Architecture(Inspector(files))
        a = _at(files, "unit.py", "def pitch(): return 9")
        b = _at(files, "zone.py", "def y(): return 1")
        doc = _document(scope, "adapter-placement", modules=["unit.py"], adapters=[b], ordinary=[a])
        result = scope.describe(doc)
        self.assertEqual((result["status"], result["observed"]), ("deviation", 2))
        self.assertTrue(all(d["outside"] for d in result["definitions"]))
        for bad in (dict(doc, adapters=[a]), dict(doc, ordinary=[]), dict(doc, ordinary=[b, a]),
                    dict(doc, adapters=[b, b]), dict(doc, modules=["absent.py"])):
            self.assertUnknown(scope.describe(bad))

    def test_manager_role_is_supplied_and_bound_to_exact_target(self):
        files = {"plain.py": "from digits import row as r\ndef gap(x): return r(x)\n",
                 "manager.py": "def width(): return 3\n", "digits.py": "def row(i): return i\n"}
        scope = Architecture(Inspector(files))
        op = _at(files, "digits.py", "def row(i): return i")
        doc = _document(scope, "manager", manager="plain.py", operations=[op])
        self.assertEqual(scope.describe(doc)["status"], "conforms")
        changed = scope.describe(dict(doc, manager="manager.py"))
        self.assertEqual(changed["status"], "deviation")
        self.assertEqual(changed["sites"][0]["role"], "outside")
        self.assertUnknown(scope.describe(dict(doc, manager="digits.py")))
        self.assertUnknown(scope.describe(dict(doc, operations=[(op[0], op[1], op[2]-1)])))

    def test_resolved_witness_survives_open_site_with_lower_bound(self):
        fn = "def extend(width): return step(1)+step(4)+width(2)"
        files = {"length.py": "def step(k): return k\n",
                 "ink.py": f"from length import step\n{fn}\n"}
        scope = Architecture(Inspector(files))
        doc = _document(scope, "resource-sites", resource="length.py", caller=_at(files, "ink.py", fn),
                        operations=[_at(files, "length.py", "def step(k): return k")], maximum=1)
        answer = scope.describe(doc)
        self.assertEqual((answer["status"], answer["observed"]), ("deviation", 2))
        self.assertFalse(answer["complete"])
        self.assertEqual([s["role"] for s in answer["sites"]], ["counted", "counted", "unresolved"])
        self.assertIsNone(answer["sites"][-1]["target"])
        self.assertUnknown(scope.describe(dict(doc, maximum=2)))
        self.assertUnknown(scope.describe(dict(doc, resource="ink.py")))
        self.assertUnknown(scope.describe(dict(doc, operations=doc["operations"] * 2)))
        self.assertUnknown(scope.describe(dict(doc, maximum=-1)))

    def test_static_sites_across_mutually_exclusive_arms(self):
        fn = "def draw(tall):\n    if tall: return offset(2)\n    return offset(4)"
        files = {"dots.py": f"def offset(k): return k\n{fn}\n"}
        scope = Architecture(Inspector(files))
        doc = _document(scope, "resource-sites", resource="dots.py", caller=_at(files, "dots.py", fn),
                        operations=[_at(files, "dots.py", "def offset(k): return k")], maximum=1)
        answer = scope.describe(doc)
        self.assertEqual((answer["status"], answer["observed"]), ("deviation", 2))
        self.assertEqual([site["line"] for site in answer["sites"]], [3, 4])

    def test_same_spelling_does_not_merge_java_overloads(self):
        value = "static int size(int n){return n;}"
        flag = "static int size(boolean n){return 4;}"
        files = {"Scale.java": f"class Scale {{ {value} {flag} }}",
                 "Page.java": "class Page { static int width(){return Scale.size(6);} }",
                 "Legend.java": "class Legend { static int height(){return Scale.size(true);} }"}
        scope = Architecture(Inspector(files))
        for method, caller in ((value, "Page.java"), (flag, "Legend.java")):
            with self.subTest(caller=caller):
                doc = _document(scope, "single-layer", target=_at(files, "Scale.java", method),
                                layers={"Scale.java": 1, "Page.java": 0, "Legend.java": 2})
                answer = scope.describe(doc)
                self.assertEqual((answer["status"], answer["observed"]), ("conforms", 1))
                self.assertEqual([s["file"] for s in answer["sites"]], [caller])

    def test_same_file_and_utility_callers_have_different_roles(self):
        files = {"marks.py": "def size(): return 4\ndef base(): return size()\n",
                 "brush.py": "import marks\ndef angle(): return marks.size()\n"}
        scope = Architecture(Inspector(files))
        doc = _document(scope, "single-layer", target=_at(files, "marks.py", "def size(): return 4"),
                        layers={"brush.py": "utility", "marks.py": 1})
        self.assertEqual(scope.describe(doc)["observed"], 1)
        changed = scope.describe(dict(doc, layers={"brush.py": 2, "marks.py": 1}))
        self.assertEqual((changed["status"], changed["observed"]), ("deviation", 2))

    def test_shadowing_and_missing_calls_remain_unresolved(self):
        for fn in ("def span(step): return step(2)", "def span(): return absent(2)",
                   "def span(): return step(x=2)"):
            files = {"strip.py": f"from sizes import step\n{fn}\n",
                     "sizes.py": "def step(x): return x\n"}
            scope = Architecture(Inspector(files))
            result = scope.describe(_document(scope, "dependencies", source="strip.py", allowed=[]))
            self.assertUnknown(result)
            self.assertEqual([s["role"] for s in result["sites"]], ["unresolved"])

    def test_unsupported_modules_and_unavailable_sources(self):
        for files in (
            {"view.py": "def broken("},
            {"view.py": "def outer():\n    def inner(): return 2\n    return 2\n"},
            {"view.py": "def shape(): return 2\n", "scale.java": "class Scale {}"},
            {"view.py": "from typeface import *\ndef pad(): return width()\n"},
            {"Box.java": "class Box { static int size(){class Inner {} return 1;} }"},
            {"Box.java": "class Box { static int size(){return 1;} } class More {}"},
            {"Cell.java": "class Cell { int size(){return 1;} }"},
            {"view.js": "function render(){return 2;}"},
        ):
            with self.subTest(files=tuple(files)):
                scope = Architecture(Inspector(files))
                self.assertIsNone(scope.snapshot)
                self.assertUnknown(scope.describe(_document(scope, "dependencies", source=next(iter(files)), allowed=[])))

    def test_budgets_and_index_failure_never_publish_partial_results(self):
        files = {"lines.py": "def y(): return 1\ndef top(): return y()+y()\n"}
        view = Inspector(files)
        doc = _document(Architecture(view), "dependencies", source="lines.py", allowed=[])
        for limits in ({"max_files": 0}, {"max_nodes": 1}, {"max_calls": 1}):
            self.assertUnknown(Architecture(view, **limits).describe(doc))
        for bad in (-1, False, 1 << 32):
            with self.assertRaises(ValueError):
                Architecture(view, max_calls=bad)
        scope = Architecture(view)
        with patch.object(Callers, "index", side_effect=ValueError("unpublished detail")) as index:
            for _ in range(2):
                answer = scope.describe(doc)
                self.assertUnknown(answer)
                self.assertEqual(answer["sites"], [])
                self.assertNotIn("unpublished", json.dumps(answer))
            index.assert_called_once()

    def test_declaration_only_contract_does_not_require_resolution(self):
        scope = Architecture(Inspector({"face.py": "def left(calc): return calc(2)\n"}))
        with patch.object(Callers, "index", side_effect=AssertionError("unexpected resolution")):
            answer = scope.describe(_document(scope, "layer-count", layers={"face.py": 3},
                                               minimum=1, maximum=1))
        self.assertTrue(answer["complete"])
        self.assertEqual(answer["status"], "conforms")

    def test_exact_utf8_spans_without_source_text_or_document_data(self):
        fn = "def ordinate(): return 76481239"
        files = {"screen.py": f"# 布局\n{fn}\n", "stroke.py": "from screen import ordinate\ndef y(): return ordinate()\n"}
        scope = Architecture(Inspector(files))
        doc = _document(scope, "single-layer", target=list(_at(files, "screen.py", fn)),
                        layers={"screen.py": 1, "stroke.py": 0})
        result = scope.describe(json.loads(json.dumps(doc)))
        self.assertEqual(result["definitions"][0]["byteOffset"]["start"], len("# 布局\n".encode()))
        self.assertEqual(result["sites"][0]["target"]["line"], 2)
        for token in ("ordinate", "76481239", scope.snapshot):
            self.assertNotIn(token, json.dumps(result))
