"""File-level direct dependencies in small, non-executed UI examples."""
import json
import unittest
from unittest.mock import patch

from jstring import Evaluator, Inspector
from jstring.dependencies import Dependencies, _components, check_layers
from jstring.typed_calls import TypedCalls


FILES = {
    "card.py": "from ink import tone as pick\ndef pad(): return 3\ndef draw(): return pick() + pick()",
    "ink.py": "import card\ndef tone(): return 5\ndef width(): return card.pad()",
    "panel.py": "import card\ndef tone(): return 9\ndef width(): return card.pad()",
}


def query(view, file):
    return view.at_position(file, 1, 1, facts="dependencies")["facts"]["dependencies"]


class DependencyTests(unittest.TestCase):
    def test_distinct_sites_and_component_exclude_incoming_file(self):
        view = Inspector(FILES)
        fact = query(view, "card.py")
        self.assertEqual(fact["basis"], "resolved-direct-calls")
        self.assertFalse(fact["complete"])
        self.assertTrue(fact["subgraphComplete"])
        self.assertTrue(fact["cyclic"])
        self.assertEqual(fact["component"], ["card.py", "ink.py"])
        self.assertEqual(fact["outgoingCount"], 2)
        for site in fact["outgoing"]:
            self.assertEqual(site["target"]["file"], "ink.py")
            self.assertEqual(site["target"]["line"], 2)
        self.assertNotEqual(fact["outgoing"][0]["byteOffset"], fact["outgoing"][1]["byteOffset"])
        feeder = query(view, "panel.py")
        self.assertEqual(feeder["component"], ["panel.py"])
        self.assertIs(feeder["cyclic"], False)
        self.assertEqual(json.loads(json.dumps(fact)), fact)

    def test_same_file_recursion_and_imports_are_not_cross_file_calls(self):
        view = Inspector({"box.py": "import label\ndef draw(): return draw()",
                          "label.py": "import box\ndef title(): return 1"})
        fact = query(view, "box.py")
        self.assertEqual(fact["outgoing"], [])
        self.assertIs(fact["cyclic"], False)
        self.assertFalse(fact["complete"])
        for excluded in ("indirect calls", "non-call references", "build configurations", "language groups"):
            self.assertIn(excluded, " ".join(fact["reasons"]))

    def test_unresolved_site_is_not_a_negative_or_an_invented_edge(self):
        view = Inspector({**FILES, "event.py": "def tap(tone): return tone()"})
        event = query(view, "event.py")
        self.assertFalse(event["subgraphComplete"])
        self.assertEqual(event["unresolvedCount"], 1)
        self.assertEqual(event["unresolved"][0]["line"], 1)
        self.assertEqual(event["outgoing"], [])
        self.assertIsNone(event["cyclic"])
        panel = query(view, "panel.py")
        self.assertEqual(panel["unresolvedCount"], 0)
        self.assertEqual(panel["groupUnresolvedCount"], 1)
        self.assertIsNone(panel["cyclic"])
        self.assertTrue(query(view, "card.py")["cyclic"])

    def test_ecma_group_and_ambiguous_import(self):
        sources = {"menu.ts": "import {tint} from './color'; export function draw(){return tint();}",
                   "color.js": "export function tint(){return 1;}", "bad.py": "def ("}
        view = Inspector(sources)
        fact = query(view, "menu.ts")
        self.assertTrue(fact["subgraphComplete"])
        self.assertEqual(fact["group"], "ecma")
        self.assertEqual(fact["outgoing"][0]["target"]["file"], "color.js")
        duplicate = view.updated({**sources, "color.ts": sources["color.js"]})
        self.assertEqual(query(duplicate, "menu.ts")["unresolvedCount"], 1)
        self.assertEqual(query(duplicate, "menu.ts")["outgoing"], [])

    def test_typed_overload_selects_the_exact_declaration(self):
        view = Inspector({"Tile.java": "class Tile {int draw(){return Ui.pad(2);}}",
                          "Ui.java": "class Ui {static int pad(boolean b){return 1;}\n"
                                     "static int pad(int n){return n;}}"})
        fact = query(view, "Tile.java")
        self.assertEqual(fact["outgoing"][0]["target"]["line"], 2)

    def test_lazy_per_group_snapshot_cache_and_detached_answers(self):
        view = Inspector({**FILES, "extra.js": "export function render(){}"})
        with patch.object(Dependencies, "_build", autospec=True, side_effect=Dependencies._build) as build:
            self.assertNotIn("dependencies", view.at_position("card.py", 1, 1)["facts"])
            build.assert_not_called()
            original = query(view, "card.py")
            original["outgoing"][0]["target"].clear()
            original["component"].clear()
            self.assertEqual(query(view, "card.py")["outgoing"][0]["target"]["file"], "ink.py")
            self.assertEqual(query(view, "ink.py")["component"], ["card.py", "ink.py"])
            self.assertEqual(build.call_count, 1)
            query(view, "extra.js")
            self.assertEqual(build.call_count, 2)
            changed = view.updated({**FILES, "ink.py": "def tone(): return 8"})
            self.assertIs(query(changed, "card.py")["cyclic"], False)
            self.assertTrue(query(view, "card.py")["cyclic"])
            self.assertEqual(build.call_count, 3)

    def test_unavailable_or_unsupported_sources_never_suggest_an_empty_graph(self):
        for file, source in [("p.c", "int pad(){return 1;}"), ("p.rs", "fn pad(){}"),
                             ("p.sql", "SELECT 1;"), ("p.py", "def pad(): return 2")]:
            with self.subTest(file=file):
                fact = query(Inspector({file: source, "broken.py": "def ("}), file)
                self.assertFalse(fact["subgraphComplete"])
                self.assertIsNone(fact["cyclic"])
                self.assertIsNone(fact["component"])
                self.assertRegex(" ".join(fact["reasons"]), "unavailable|unsupported")

    def test_limits_cache_failures_without_publishing_partial_graphs(self):
        ev = Evaluator(FILES)
        for key, limit in [("files", 1), ("nodes", 1), ("edges", 2), ("steps", 8)]:
            with self.subTest(key=key):
                index = Dependencies(ev, TypedCalls(ev), **{"max_" + key: limit})
                with patch.object(index, "_build", wraps=index._build) as build:
                    for file in FILES:
                        fact = index.describe(file, ev.root_of(file))
                        self.assertFalse(fact["subgraphComplete"])
                        self.assertIsNone(fact["cyclic"])
                        self.assertIn("limit exceeded", " ".join(fact["reasons"]))
                        self.assertNotIn("outgoing", fact)
                    build.assert_called_once_with("python")
        with self.assertRaises(ValueError):
            Dependencies(ev, TypedCalls(ev), max_steps=True)
        with self.assertRaises(ValueError):
            Dependencies(ev, TypedCalls(ev.updated(FILES)))
        with self.assertRaises(ValueError):
            Dependencies(ev, TypedCalls(ev)).describe("ink.py", ev.root_of("card.py"))

    def test_evidence_cap_preserves_count_and_witnessed_cycle(self):
        repeated = "import ink\ndef pad(): return 1\ndef draw():\n" + "    ink.tone()\n" * 65
        fact = query(Inspector({**FILES, "card.py": repeated}), "card.py")
        self.assertTrue(fact["cyclic"])
        self.assertFalse(fact["subgraphComplete"])
        self.assertEqual(fact["outgoingCount"], 65)
        self.assertEqual(len(fact["outgoing"]), 64)

    def test_iterative_traversal_of_a_long_ring(self):
        n = 1500
        forward = {i: {(i + 1) % n} for i in range(n)}
        reverse = {i: {(i - 1) % n} for i in range(n)}
        members = _components(forward, reverse)
        self.assertEqual(members[0], tuple(range(n)))
        self.assertIs(members[0], members[n - 1])

    def test_only_explicit_horizontal_contracts_can_skip_layers(self):
        for target, expected in [(0, "upward"), (1, "same"), (2, "adjacent"), (5, "skips"),
                                 ("utility", "utility"), (True, "unknown"), (-1, "unknown"),
                                 (None, "unknown"), ("2", "unknown")]:
            with self.subTest(target=target):
                self.assertEqual(check_layers("a", "b", {"a": 1, "b": target}), expected)
        self.assertEqual(check_layers("a", "b", {"b": 5}), "unknown")
        self.assertEqual(check_layers("a", "b", {"a": "utility", "b": 5}), "utility")
