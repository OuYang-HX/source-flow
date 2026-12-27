"""Public program facts and CLI integration on synthetic UI configuration."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from jstring import Evaluator, Inspector
from jstring.cli import main


SHOW = """def show(active):
    pad = 2
    width = pad * 3
    if active:
        caption(width)
    else:
        caption(0)
"""


def span(source, expression):
    data = expression.encode()
    start = source.encode().rindex(data)
    return start, start + len(data)


class InspectorTests(unittest.TestCase):
    def test_scalar_across_grammars(self):
        expr = "2 + 3 * 4"
        for ext, body in [
            ("java", "class Page { void show(){caption(%s);} }"),
            ("py", "caption(%s)"), ("js", "caption(%s);"), ("ts", "caption(%s);"),
            ("tsx", "const tab = <Tab width={%s} />;"), ("ets", "function show(){caption(%s);}"),
            ("go", "package ui\nfunc show(){caption(%s)}\n"), ("rs", "fn show(){caption(%s);}"),
            ("c", "void show(){caption(%s);}"), ("cpp", "void show(){caption(%s);}"),
            ("sql", "SELECT %s AS width;"),
        ]:
            with self.subTest(ext=ext):
                file, src = "ui." + ext, body % expr
                result = Inspector({file: src}).at(file, *span(src, expr), facts="value")
                value = result["facts"]["value"]
                self.assertTrue(value["complete"], value)
                self.assertEqual((value["kind"], value["value"]), ("integer", 14))

    def test_position_and_range_agree_on_locals_control_and_liveness(self):
        inspector = Inspector({"ui.py": SHOW})
        answer = inspector.at_position("ui.py", 5, 17)
        self.assertEqual(answer, inspector.at("ui.py", *span(SHOW, "width")))
        self.assertEqual(answer["scope"], ["show"])
        facts = answer["facts"]
        self.assertEqual(facts["value"]["value"], 6)
        self.assertEqual([p["line"] for p in facts["value"]["definitions"]], [2, 3])
        width, = facts["symbols"]["symbols"]
        self.assertEqual(width["name"], "width")
        graph = facts["control"]
        self.assertEqual(graph["branches"][0]["arm"], "true")
        self.assertEqual(graph["complexity"], 2)
        self.assertEqual({e["kind"] for e in graph["edges"]}, {"true", "false", "next"})
        flow = facts["flow"]
        self.assertTrue(flow["complete"], flow)
        block = next(b for b in flow["blocks"] if b["id"] == graph["selectedBlock"])
        variable = next(v for v in flow["variables"] if v["name"] == "width")
        self.assertIn(variable["id"], block["liveIn"])
        self.assertEqual(variable["declaration"], width["declaration"])

    def test_on_demand_syntax_and_batch_isolation(self):
        src = 'function show(){ const width=8; { const width=4; caption(width); } caption(width); }'
        inspector = Inspector({"ui.js": src})
        outer = span(src, "width")
        inner = span(src[:src.index(" }")], "width")
        with patch("jstring.inspection.CallIndex", side_effect=AssertionError), \
                patch("jstring.bindings.Bindings", side_effect=AssertionError), \
                patch.object(Evaluator, "at_many", side_effect=AssertionError):
            syntax = inspector.at("ui.js", *outer, facts="syntax")["facts"]
            self.assertEqual(list(syntax), ["syntax"])
            self.assertEqual(syntax["syntax"]["unit"]["name"], "show")
        facts = "value,symbols"
        items = inspector.at_many("ui.js", [outer, inner, outer], facts=facts)
        self.assertEqual([i["facts"]["value"]["value"] for i in items], [8, 4, 8])
        items[0]["facts"]["symbols"]["symbols"].clear()
        self.assertEqual(items[2], inspector.at("ui.js", *outer, facts=facts))
        self.assertNotEqual(items[0], items[2])

    def test_call_candidates_are_name_based_and_snapshot_local(self):
        files = {"ui.py": SHOW, "one.py": "def caption(width): pass",
                 "two.py": "def caption(width): pass", "other.js": "function caption(width){}"}
        first = Inspector(files)
        second = first.updated({k: v for k, v in files.items() if k != "two.py"})
        for instance, expected in [(second, ["one.py"]), (first, ["one.py", "two.py"])]:
            calls = instance.at_position("ui.py", 1, 5, facts=["calls"], unit=True)["facts"]["calls"]
            self.assertEqual(calls["basis"], "syntactic-name")
            self.assertEqual(calls["callCount"], 2)
            self.assertEqual([m["file"] for m in calls["sites"][0]["candidates"]], expected)
        reverse = first.at_position("one.py", 1, 5, facts="calls", unit=True)["facts"]["calls"]
        self.assertEqual([r["line"] for r in reverse["references"]], [5, 7])

    def test_string_evidence_and_literal_positions(self):
        src = "import labels\ncaption(labels.TITLE)\n"
        files = {"ui.py": src, "labels.py": 'TITLE = "Home"'}
        for instance, complete in [(Inspector(files), True), (Inspector(Evaluator(files)), False)]:
            result = instance.at("ui.py", *span(src, "labels.TITLE"), facts="value")["facts"]["value"]
            self.assertEqual(result["complete"], complete)
            if complete:
                self.assertIn("labels.py", {s.get("file") for s in result["explanation"]["steps"]})
            else:
                self.assertTrue(result["reasons"])
        for file, text in [("ui.py", 'caption("主页")'), ("ui.js", 'caption("主页")'),
                           ("Page.java", 'class Page{void show(){/* 🪟 */ caption("主页");}}')]:
            result = Inspector({file: text}).at_position(file, 1, text.index("主") + 1, facts="value")
            self.assertEqual(result["facts"]["value"]["value"], "主页")

    def test_invalid_selection_unsupported_and_budget(self):
        inspector = Inspector({"ui.py": SHOW, "tabs.sql": "SELECT 1;"})
        with self.assertRaises(ValueError):
            inspector.at_position("ui.py", 1, 2, facts="typo")
        with self.assertRaisesRegex(ValueError, "query limit"):
            inspector.at_many("ui.py", [(0, 1)] * 2049)
        for result in [inspector.at("ui.py", -1, 1),
                       inspector.at_position("missing.py", 1, 1),
                       inspector.at_position("tabs.sql", 1, 8, facts="symbols,control,flow")]:
            for fact in result["facts"].values():
                self.assertFalse(fact["complete"])
                self.assertTrue(fact["reasons"])


class InspectionCliTests(unittest.TestCase):
    def invoke(self, *args, sources, rows=()):
        out = io.StringIO()
        with patch.object(Path, "read_bytes", autospec=True, side_effect=sources.__getitem__), \
                patch("sys.stdin", io.StringIO(json.dumps(rows))), redirect_stdout(out):
            self.assertEqual(main(args), 0)
        return [json.loads(s) for s in out.getvalue().splitlines()]

    def test_unit_and_companion_paths(self):
        folder = Path.cwd().parent / "ui-fixture"
        page, helper = folder / "ui.py", folder / "labels.py"
        sources = {page: SHOW.encode(), helper: b"def caption(width): pass"}
        result, = self.invoke("inspect", str(page), "--with-source", str(helper),
                              "--line", "5", "--column", "17", "--unit", "--facts", "syntax,calls",
                              sources=sources)
        self.assertEqual(set(result["facts"]), {"syntax", "calls"})
        self.assertEqual(result["facts"]["syntax"]["kind"], "function_definition")
        match, = result["facts"]["calls"]["sites"][0]["candidates"]
        self.assertEqual(match["file"], "@2/labels.py")
        self.assertEqual(result["file"], "@1/ui.py")
        self.assertNotIn(str(folder), str(result))
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["inspect", str(page), "--unit", "--start", "0", "--end", "1"])

    def test_annotation_retains_input_and_literal_object_keys(self):
        path = Path.cwd().parent / "ui-fixture" / "panel.js"
        config = '{"file": ["Left", "Right"], "kind": "tabs"}'
        src = '/* 导航 */ caption(' + config + ')'
        def selection(text):
            start, end = span(src, text)
            return {"text": text, "range": {"byteOffset": {"start": start, "end": end}}}

        row = dict(selection("caption(" + config + ")"), file=str(path),
                   metaVariables={"single": {"CONFIG": selection(config)}})
        good, stale = self.invoke("annotate", "--capture", "CONFIG", "--facts", "value", str(path),
                                  sources={path: src.encode()}, rows=[row, dict(row, text="stale")])
        analysis = good.pop("analysis")
        self.assertEqual(good, row)
        self.assertEqual(analysis["file"], "@1/panel.js")
        self.assertEqual(analysis["facts"]["value"]["value"], json.loads(config))
        self.assertIn("error", stale["analysis"])
