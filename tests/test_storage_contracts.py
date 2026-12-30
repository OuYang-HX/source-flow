"""Review and public contract checks independent of the registered scores."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jstring import Inspector
from jstring.review_context import _fact_summary
from tests.test_route_queries import span, observe
from evaluation.quality import (integer_crosscheck, integer_replay, replay_compare,
                                routes, storage_examples)


class StorageContracts(unittest.TestCase):
    def test_summary_is_bound_to_the_declaration_and_domain(self):
        file, key = "Plate.java", "int_summaries"
        method = "static int row(int w) { return w*w; }"
        source = "// 图\nclass Plate { "+method+" }"
        point = span(source, method)
        view = Inspector({file: source})

        def ask(items):
            return view.assess(file, **point, fact=key, contract=dict(intervals=items))

        plain = view.at(file, **point, facts=key)
        self.assertFalse(plain["facts"][key]["complete"])
        fact = ask([[-3, 3]])
        self.assertEqual(fact["facts"][key]["values"], [0, 1, 4, 9])
        self.assertEqual(_fact_summary(fact)["facts"][key]["parameters"], 1)
        self.assertEqual(ask([[1, 1]])["facts"][key]["values"], [1])
        self.assertEqual(plain, view.at(file, **point, facts=key))
        for items in ([], [[1, -1]], [[0, 128]], [[0, 2], [1, 2]]):
            self.assertFalse(ask(items)["facts"][key]["complete"])
        for items in ([[True, 1]], [[1]], [[2**31, 2**31]], [[0, 2]]*5):
            with self.assertRaises(ValueError):
                ask(items)
        result = observe({file: source}, file, method, key)
        self.assertTrue(result["needsReview"])
        self.assertTrue({"inputs", "sites", "values"}.isdisjoint(result["after"]["facts"][key]))

    def test_cleanup_position_and_traversal_order_are_both_required(self):
        key, file = "completion_order", "chart.py"
        text = ("def draw(left):\n"
                "    try:\n        flag = 1\n        if left:\n            return\n"
                "    finally:\n        light = 2\n        shape = 3\n")
        view = Inspector({file: text})
        entry = span(text, "flag = 1")
        later = [span(text, mark) for mark in ("light = 2", "shape = 3")]

        def ask(sites):
            return view.assess(file, **entry, fact=key, contract=dict(following=sites))

        row = ask(later)
        self.assertEqual(row["facts"][key]["status"], "all")
        self.assertEqual(_fact_summary(row)["facts"][key]["entered"], 2)
        self.assertEqual(ask(later[::-1])["facts"][key]["status"], "none")
        for invalid in ([entry], [later[0]]*2, []):
            self.assertFalse(ask(invalid)["facts"][key]["complete"])
        for invalid in ([dict(entry, file="other.py")], [dict(start=True, end=4)], later*3):
            with self.assertRaises(ValueError):
                ask(invalid)
        row["facts"][key]["executions"].clear()
        self.assertEqual(len(ask(later)["facts"][key]["executions"]), 2)
        hidden = observe({file: text}, file, "flag = 1", key)["after"]["facts"][key]
        self.assertTrue({"executions", "witnesses"}.isdisjoint(hidden))

    def test_replay_adapter_only_switches_the_two_solver_keys(self):
        file = "Plate.java"
        text = "class Plate {static int draw(){ byte y=127; y++; return y; }}"
        snapshot = {file: text}
        point = span(text, "y")
        old = "syntax,state,constraints,value"
        current = "syntax,integer_state,integer_constraints,value"
        left = integer_replay._IntegerInspector(snapshot).at(file, **point, facts=old)["facts"]
        right = Inspector(snapshot).at(file, **point, facts=current)["facts"]
        for key in ("state", "constraints"):
            self.assertEqual(left[key], right["integer_"+key])
        self.assertEqual(left["syntax"], right["syntax"])
        self.assertEqual(left["value"], dict(right["value"], basis="state"))

    def test_auxiliary_hash_is_not_blindly_removed(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            name = "event_protocol.json"
            row = dict(engine="x", rows=[dict(fact=1, repeat=1)])
            row["uncompressed"] = routes.events.digest(row)
            row["rows"][0].pop("repeat")
            (folder/name).write_text(json.dumps(row))
            _, fields = replay_compare._normalize(folder, name, "x")
            self.assertEqual(fields, ["uncompressed", "engine"])
            row["rows"][0]["fact"] = 2
            (folder/name).write_text(json.dumps(row))
            with self.assertRaises(ValueError):
                replay_compare._normalize(folder, name, "x")

    def test_independent_crosscheck_and_projection(self):
        self.assertEqual(integer_crosscheck.stored(0xFFFF, "short"), -1)
        self.assertEqual(integer_crosscheck.stored(-1, "char"), 65535)
        self.assertEqual(integer_crosscheck._calc("int", "long", "<<", 1, 34), 4)
        self.assertEqual(integer_crosscheck._calc("long", "byte", "%", -13, 5), -3)
        self.assertEqual(integer_crosscheck._calc("int", "short", "/", -13, 5), -2)
        self.assertEqual(integer_crosscheck._calc("int", "short", ">>>", -1, -1), 1)
        grade = integer_crosscheck._grade
        self.assertEqual(grade(1, [True, None, True, False]), "wrong-value")
        self.assertEqual(grade(1, [None, dict(lower=2, upper=3), False, True]), "wrong-interval")
        questions, labels = storage_examples.freeze()
        self.assertEqual(len(questions), 128)
        for code in {y["cwe"] for y in labels}:
            self.assertEqual({y["bad"] for y in labels if y["cwe"] == code}, {True, False})
        self.assertEqual(storage_examples.manifest()["positions"]["anchors"], 381)
