"""Opt-in facts, exact-node contracts, release neutrality and review privacy."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.cli import main
from jstring.inspection import select_facts
from jstring.review import review
from jstring.review_context import _fact_summary

NAMES = ("object_paths", "event_protocol", "declaration_binding", "module_bindings",
         "exception_routes", "assertion_paths")


def span(source, item):
    raw = source.encode()
    start = raw.rindex(item.encode())
    return dict(start=start, end=start+len(item.encode()))


def observe(src, file, text, fact, values=False):
    site = dict(text=text, range=dict(byteOffset=span(src[file], text)))
    records = [dict(file=file, ruleId="drawing", metaVariables=dict(single=dict(V=site)), **site)]
    data = {k: v.encode() for k, v in src.items()}
    result = review(data, dict(data), records, captures="V", facts=fact, include_values=values)
    return result["items"][0]


class RouteQueries(unittest.TestCase):
    def test_new_queries_are_explicit_and_unknown_is_still_renderable(self):
        self.assertEqual(len(select_facts("all")), 16)
        self.assertFalse(set(NAMES) & set(select_facts("all")))
        self.assertTrue(set(NAMES) <= set(select_facts("full")))
        view = Inspector({"panel.py": "def panel(): pass\n"})
        result = view.at("panel.py", 13, 17, facts=NAMES)
        summary = _fact_summary(result)["facts"]
        self.assertEqual(set(summary), set(NAMES))
        for name, facts in result["facts"].items():
            self.assertFalse(facts["complete"], name)
            self.assertTrue(summary[name]["reasons"], name)

    def test_event_protocol_is_scoped_and_malformed_contracts_cannot_set_an_answer(self):
        src = "# 色彩\ndef shape(wide):\n    if wide:\n        trace()\n    paint()\n"
        file, name = "panel.py", "event_protocol"
        view = Inspector({file: src})
        target = span(src, "paint()")
        event = dict(**span(src, "trace()"), next=[1, 1])
        cond = dict(events=[event], initial=0, phase="before", allowed=[1])

        def ask(policy):
            return view.assess(file, **target, fact=name, contract=policy)

        plain = view.at(file, **target, facts=name)
        self.assertFalse(plain["facts"][name]["complete"])
        result = ask(cond)
        self.assertEqual(_fact_summary(result)["facts"][name]["status"], "mixed")
        saved = deepcopy(result)
        result["facts"][name]["witnesses"][0]["blocks"].clear()
        result["facts"][name]["events"].clear()
        self.assertEqual(saved, ask(cond))
        self.assertEqual(ask(dict(cond, allowed=[0, 1]))["facts"][name]["status"], "all")
        for invalid in (dict(initial=False), dict(events=[dict(event, next=[False])]),
                        dict(events=[dict(event, file=file)]), dict(allowed=[8]), dict(phase=0),
                        dict(extra="source"), dict(events=[event]*17)):
            with self.subTest(fields=invalid), self.assertRaises(ValueError):
                ask(dict(cond, **invalid))
        for invalid in (dict(events=[dict(event, end=event["end"]-1)]), dict(events=[event]*2),
                        dict(allowed=[1, 1]), dict(phase="exit"), dict(initial=5)):
            incomplete = ask(dict(cond, **invalid))["facts"][name]
            self.assertFalse(incomplete["complete"])
            self.assertEqual((incomplete["states"], incomplete["witnesses"]), ([], []))
        self.assertEqual(plain, view.at(file, **target, facts=name))

    def test_cli_assertion_domain_keeps_inputs_explicit_and_separate(self):
        file, fact = "Draw.java", "assertion_paths"
        src = "// 点\nclass Draw { static void mark(boolean ok) { assert ok; } }"
        target = span(src, "assert ok;")
        view = Inspector({file: src})
        wide = view.at(file, **target, facts=fact)
        self.assertEqual(wide["facts"][fact]["enabled"]["verdict"], "mixed")
        for flag, expected in ((True, "always-pass"), (False, "always-stop")):
            result = io.StringIO()
            with redirect_stdout(result), patch.object(Path, "read_bytes", return_value=src.encode()):
                self.assertEqual(main(["inspect", file, "--start", str(target["start"]), "--end", str(target["end"]),
                                       "--facts", fact, "--contract", json.dumps({"inputs": [[flag]]})]), 0)
            answer = json.loads(result.getvalue())["facts"][fact]
            self.assertEqual(answer["enabled"]["verdict"], expected)
            self.assertEqual(answer["disabled"]["verdict"], "skipped")
        for invalid in ([[1]], [[None]], ["true"], [[True]*9], [[True]]*257):
            with self.assertRaises(ValueError):
                view.assess(file, **target, fact=fact, contract={"inputs": invalid})
        self.assertEqual(wide, view.at(file, **target, facts=fact))

    def test_boolean_paths_require_review_and_arguments_are_private(self):
        file, name = "draw.py", "assertion_paths"
        src = {file: "def mark(ready):\n    assert ready\n"}
        public = observe(src, file, "assert ready", name)
        self.assertTrue(public["needsReview"])
        self.assertIn("after-assertion_paths-conditional-domain", public["reasons"])
        raw = observe(src, file, "assert ready", name, True)["after"]
        for mode in ("enabled", "disabled"):
            for key in ("witnesses", "rows"):
                self.assertTrue(raw["facts"][name][mode][key])
                self.assertNotIn(key, public["after"]["facts"][name][mode])
                self.assertNotIn(key, _fact_summary(raw)["facts"][name][mode])
        self.assertEqual(_fact_summary(public["after"]), _fact_summary(raw))

    def test_object_graphs_are_not_shared_back_to_the_caller(self):
        file, name = "Draw.java", "object_paths"
        src = {file: "class Draw { static void mark(){} static void draw(boolean wide) { "
                     "Ink a=new Ink(); Ink b=a; if(wide) b=new Ink(); mark(); } }",
               "Ink.java": "class Ink {}"}
        view = Inspector(src)
        target = span(src[file], "mark()")
        data = view.at(file, **target, facts=name)
        snapshot = deepcopy(data)
        self.assertEqual(_fact_summary(data)["facts"][name]["identities"]["may"], 1)
        data["facts"][name]["paths"][0]["objects"].clear()
        data["facts"][name]["pairs"].clear()
        self.assertEqual(view.at(file, **target, facts=name), snapshot)
        report = observe(src, file, "mark()", name)
        self.assertTrue(report["needsReview"])
        self.assertNotIn("paths", report["after"]["facts"][name])
        self.assertEqual(snapshot["facts"][name], observe(src, file, "mark()", name, True)["after"]["facts"][name])

    def test_exception_identity_and_exit_are_separate(self):
        file, fact = "draw.py", "exception_routes"
        src = {file: "def draw():\n    try:\n        raise ValueError()\n    finally:\n        raise TypeError()\n"}
        result = observe(src, file, "raise ValueError()", fact)
        brief = _fact_summary(result["after"])["facts"][fact]
        self.assertIs(brief["selectedEscapes"], False)
        self.assertIs(brief["exitsExceptionally"], True)
        self.assertGreaterEqual(brief["steps"], 3)
        self.assertTrue(result["needsReview"])

    def test_binding_origins_and_external_declaration_summary(self):
        file, fact = "draw.py", "module_bindings"
        first = {file: "shade = len\n"}
        item = observe(first, file, "len", fact)
        info = _fact_summary(item["after"])["facts"][fact]
        self.assertEqual((info["status"], info["namespaceStatus"]), ("assigned", "missing"))
        self.assertTrue(info["conditional"])
        src = {file: "from pen import dot\ndot()\n", "pen.py": "def dot(color): pass\n"}
        fact = "declaration_binding"
        row = observe(src, file, "dot()", fact)
        summary = _fact_summary(row["after"])["facts"][fact]
        self.assertTrue(summary["complete"], summary)
        self.assertEqual((summary["parameters"], summary["arguments"]), (1, 0))
        self.assertTrue(row["needsReview"])
