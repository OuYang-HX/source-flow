"""Public transfer-graph boundaries, without executing the supplied source."""
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from jstring import Inspector, Reason, Request
from jstring.decision_errors import is_strict
from jstring.direct_calls import IndexLimit
from tests.test_input_transfer_public import CALLER, LEAF, area
from tests.test_transfer_graph import expand, layers


def request(path, text, receiver, entry):
    a, b = area(text, entry)
    return Request(path, *area(text, receiver), "transfer_graph",
                   {"entry": dict(file=path, start=a, end=b)})


def fact(result):
    return result.answer["facts"]["transfer_graph"]


class TransferGraphAPI(unittest.TestCase):
    def test_large_count_without_expansion(self):
        drawing = layers(14, 6)
        query = request("tiles.py", drawing, "tone", "color")
        view = Inspector({"tiles.py": drawing})
        a, b, c = view.decide_many([query, replace(query, fact="input_transfer"), query])
        self.assertEqual((a.reason, b.reason, c.reason), (Reason.SOLVED, Reason.EXHAUSTED, Reason.SOLVED))
        graph = fact(a)
        self.assertEqual(graph["pathCount"], str(14**6))
        self.assertEqual(graph["pathCount"], graph["relationCounts"]["entry"])
        self.assertEqual(len(graph["nodes"]), 7)
        self.assertLess(len(json.dumps(graph)), 50000)
        self.assertEqual(a, c)
        graph["nodes"][0]["choices"][0]["steps"].clear()
        self.assertNotEqual(a, c)
        self.assertEqual(c, view.decide(query))

    def test_multi_file_anchor_and_replacement(self):
        a, b = area(CALLER, "color")
        query = Request("canvas.py", *area(LEAF, "ink"), "transfer_graph",
                        {"entry": dict(file="labels.py", start=a, end=b)})
        snapshot = {"canvas.py": LEAF, "labels.py": CALLER}
        view = Inspector(snapshot)
        result = view.decide(query)
        self.assertEqual(result.reason, Reason.SOLVED)
        self.assertEqual(fact(result)["comparison"], "all-copies")
        self.assertEqual(fact(result)["nodes"][1]["origin"]["file"], "labels.py")
        self.assertEqual(result.answer, view.assess(query.file, query.start, query.end,
                                                    fact=query.fact, contract=query.contract))
        updated = view.updated({**snapshot, "labels.py": CALLER.replace("= color", "= 57")})
        change = fact(updated.decide(query))
        self.assertEqual(change["relationCounts"], {"entry": "0", "other": "0", "literal": "1"})
        self.assertEqual(view.decide(query), result)
        self.assertEqual(view.updated({"canvas.py": LEAF}).decide(query).reason, Reason.INVALID_INPUT)

    def test_no_contract_no_analysis(self):
        text = layers(1, 1)
        view = Inspector({"tiles.py": text})
        q = request("tiles.py", text, "tone", "color")
        for contract in [None, {"entry": None}, {}, dict(q.contract, anything=1)]:
            self.assertEqual(view.decide(replace(q, contract=contract)).reason, Reason.INVALID_INPUT)
        raw = view.at(q.file, q.start, q.end, facts=q.fact)["facts"][q.fact]
        self.assertFalse(raw["complete"])
        self.assertEqual(raw["nodes"], [])
        self.assertIsNone(view._callers)

    def test_alternatives_and_competing_contracts(self):
        text = ("def dot(ink): pass\n"
                "def setpen(brush, x):\n shade = brush\n if x: shade = 44\n dot(shade)\n"
                "def colorize(primary, accent):\n setpen(primary, accent)\n setpen(accent, 1)\n")
        view = Inspector({"drawing.py": text})
        for key in ("primary", "accent", "primary"):
            q = request("drawing.py", text, "ink", key)
            g, paths = view.decide_many([q, replace(q, fact="input_transfer")])
            self.assertEqual((g.reason, paths.reason), (Reason.SOLVED, Reason.SOLVED))
            graph = fact(g)
            self.assertEqual(graph["comparison"], "mixed")
            self.assertEqual(graph["relationCounts"], {"entry": "1", "other": "1", "literal": "2"})
            self.assertEqual(list(expand(graph["nodes"])), paths.answer["facts"]["input_transfer"]["routes"])

    def test_incomplete_uncached_and_unexpected(self):
        text = layers(1, 3)
        q = request("tiles.py", text, "tone", "color")
        view = Inspector({q.file: text})
        resolver = view._ensure_callers().resolver
        with patch.object(resolver, "resolve", side_effect=ValueError("unexpected")):
            with self.assertRaisesRegex(ValueError, "unexpected"):
                view.decide(q)
        self.assertFalse(is_strict())
        self.assertEqual(view.decide(q).reason, Reason.SOLVED)
        fresh = Inspector({q.file: text})
        with patch.object(fresh._ensure_callers().resolver, "resolve", side_effect=IndexLimit()):
            limited = fresh.decide(q)
        self.assertEqual(limited.reason, Reason.EXHAUSTED)
        self.assertEqual(fact(limited)["nodes"], [])
        self.assertTrue(limited.diagnostics)
        self.assertEqual(fresh.decide(q), limited)

    def test_identical_origin_different_calls(self):
        # The same literal site has two different callers. Keep the full tail.
        src = ("def dot(ink): pass\n"
               "def brush(pigment): dot(9)\n"
               "def line(tone): brush(tone)\n"
               "def canvas(cyan):\n brush(cyan)\n line(cyan)\n")
        q = request("canvas.py", src, "ink", "cyan")
        view = Inspector({"canvas.py": src})
        graph = fact(view.decide(q))
        records = list(expand(graph["nodes"]))
        self.assertEqual([r["origin"] for r in records], [records[0]["origin"]]*2)
        self.assertEqual(sorted(len(r["calls"]) for r in records), [2, 3])
        self.assertEqual(graph["relationCounts"]["literal"], "2")
        self.assertEqual(len(graph["nodes"]), 4)
