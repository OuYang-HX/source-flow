"""Positioned calls and local facts across the CLI, snapshots and review summaries."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.cli import main
from jstring.inspection import select_facts
from jstring.review import _Site
from jstring.review_context import _fact_summary
from tests.test_contracts import assess, selected
from tests.test_input_contexts import _simple


def rendered(key, answer, include=False):
    return _Site("a", None, key, (1, 2), (1, 2), facts={key: answer}).render(include)


def summary(key, answer):
    return _fact_summary(rendered(key, answer))["facts"][key]


def offset(text, token):
    start = text.encode().index(token.encode())
    return dict(start=start, end=start+len(token.encode()))


_JS = ("// 调色\nfunction mix(v, w) {return v;} "
       "function draw() {return §mix(7,...[,])§;}")
_REQUIRE = dict(target=offset(_JS, "mix"), required=[offset(_JS, "w")], minimum=2, maximum=2)


class PositionalInterfaces(unittest.TestCase):
    def test_opt_in_standard_bundle_unchanged(self):
        keys = {"input_contexts", "argument_sources", "argument_slots", "assignment_pairs",
                "class_state", "named_inputs"}
        self.assertEqual(len(select_facts("all")), 16)
        self.assertFalse(keys.intersection(select_facts("all")))
        self.assertLessEqual(keys, set(select_facts("full")))
        with self.assertRaises(ValueError):
            select_facts("argument_shape")  # validation belongs to arity

    def test_hole_and_count_are_different_requirements(self):
        view, span = selected("mix.js", _JS)
        key = "argument_slots"
        plain = view.at(*span, facts=key)["facts"][key]
        self.assertEqual((plain["count"], plain["shape"]), (2, "compatible"))
        self.assertIsNone(plain["comparison"])
        item = assess(view, span, key, **_REQUIRE)
        self.assertEqual(summary(key, item)["status"], "violated")
        self.assertEqual(item["comparison"]["placeholders"], [1])
        self.assertEqual(item["comparison"]["count"], "in-range")
        item["groups"].clear()
        item["arguments"][0].clear()
        item["parameters"][1]["arguments"].clear()
        item = assess(view, span, key, **dict(_REQUIRE, required=[], maximum=None))
        self.assertEqual(summary(key, item)["status"], "satisfied")
        self.assertEqual(view.at(*span, facts=key)["facts"][key], plain)

    def test_argument_target_and_schema_validation(self):
        view, span = selected("mix.js", _JS)
        def ask(**update):
            return assess(view, span, "argument_slots", **dict(_REQUIRE, **update))
        for bad in (dict(minimum=True), dict(maximum=1), dict(maximum="2"),
                    dict(required=[_REQUIRE["required"][0]]*33), dict(verified=True),
                    dict(target=dict(_REQUIRE["target"], file="mix.js"))):
            with self.assertRaises(ValueError):
                ask(**bad)
        for bad in (dict(target=offset(_JS,"draw")), dict(required=[offset(_JS,"mix")]),
                    dict(required=_REQUIRE["required"]*2)):
            answer = ask(**bad)
            self.assertFalse(answer["complete"])
            self.assertIsNone(answer["comparison"])

    def test_selected_rows_are_redacted_and_do_not_cover_all_callers(self):
        case = _simple(inputs=((8721,), (5123,)))
        key = "input_contexts"
        v = Inspector(case["sources"])
        def ask():
            return v.assess(**case["selection"], fact=key, contract=case["contract"])["facts"][key]
        row = ask()
        self.assertTrue(row["selectedComplete"])
        self.assertIsNone(row["allCallersCovered"])
        self.assertEqual([r["value"] for r in row["contexts"]], [8722, 5124])
        self.assertEqual(summary(key, row)["depth"], 1)
        self.assertIsNone(summary(key, row)["allCallersCovered"])
        self.assertNotIn("8721", json.dumps(rendered(key, row)))
        self.assertNotIn("8722", json.dumps(rendered(key, row)))
        self.assertIn("8722", json.dumps(rendered(key, row, True)))
        row["contexts"][1]["arguments"][0].clear()
        row["calls"][0]["byteOffset"].clear()
        self.assertEqual(ask()["contexts"][1]["arguments"], [[5123]])
        self.assertFalse(v.at(**case["selection"], facts=key)["facts"][key]["complete"])

    def test_input_vectors_are_bounded_and_are_not_cross_products(self):
        case = _simple()
        src = ("class Paper { static int width(int x,int y){return mix(x,y);} "
               "static int mix(int a,int b){return §a-b§;} }")
        v, span = selected("Paper.java", src)
        call = dict(file=span[0], **offset(src, "mix(x,y)"))
        def ask(calls=None, inputs=None):
            return assess(v, span, "input_contexts", calls=[call] if calls is None else calls,
                          inputs=[[6,4],[4,6]] if inputs is None else inputs)
        self.assertEqual([r["value"] for r in ask()["contexts"]], [2, -2])
        for bad in (dict(inputs=[]), dict(inputs=[[1]]*33), dict(inputs=[[1]*9]),
                    dict(calls=[]), dict(calls=[call]*5), dict(calls=[dict(call, file="")]),
                    dict(inputs=[[1.0]]), dict(inputs=[["7"]]), dict(inputs=[[1 << 53]])):
            with self.assertRaises(ValueError):
                ask(**bad)
        self.assertFalse(ask(calls=case["contract"]["calls"])["complete"])
        self.assertFalse(ask(inputs=[[True, 4]])["complete"])
        self.assertFalse(ask(inputs=[[1, None]])["complete"])

    def test_cli_only_loads_supplied_snapshot(self):
        case = _simple()
        selection = case["selection"]
        key = "input_contexts"
        args = ["inspect", selection["file"], "--start", str(selection["start"]),
                "--end", str(selection["end"]), "--facts", key]
        with patch.object(Path, "read_bytes", autospec=True,
                          return_value=case["sources"][selection["file"]].encode()) as read:
            for name, expected in (("./Paper.java", True), ("Extra.java", False)):
                args_json = dict(case["contract"], calls=[dict(case["contract"]["calls"][0], file=name)])
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main([*args, "--contract", json.dumps(args_json)]), 0)
                self.assertIs(json.loads(output.getvalue())["facts"][key]["complete"], expected)
            self.assertEqual([call.args for call in read.call_args_list], [(Path("Paper.java"),)]*2)

    def test_fact_summaries_retain_positions_but_not_values(self):
        samples = (
            ("class_state", "Card.java", "class §Card§ { private int n; int tint(){return n;} }",
             dict(scope="class", fields=1, methods=1, accesses=1)),
            ("argument_sources", "a.py", "def ink(§a§):\n    return a\ndef sketch():\n    return ink(6543)\n",
             dict(paths=1, terminals={"literal":1}, unresolvedSites=0, truncated=False)),
            ("assignment_pairs", "b.go", "package board\nfunc t(a,b int) { §a,b = b,b§ }",
             dict(pairs=2, same=1, status="mixed")),
        )
        for key, file, source, expected in samples:
            v, span = selected(file, source)
            fact = v.at(*span, facts=key)["facts"][key]
            answer = summary(key, fact)
            self.assertTrue(answer["complete"], answer)
            self.assertEqual({k:answer[k] for k in expected}, expected)
            self.assertNotIn("6543", json.dumps(rendered(key, fact)))
            mutated = v.at(*span, facts=key)["facts"][key]
            for val in mutated.values():
                if type(val) is list:
                    val.clear()
            self.assertEqual(v.at(*span, facts=key)["facts"][key], fact)

    def test_go_element_indices_are_optional(self):
        key = "assignment_pairs"
        text = "package board\nfunc t() { var a [7]int; §a[2] = a[5]§ }"
        v, span = selected("b.go", text)
        row = v.at(*span, facts=key)["facts"][key]
        for include in (False, True):
            pair, = rendered(key, row, include)["facts"][key]["pairs"]
            for side in ("left", "right"):
                self.assertEqual("element" in pair[side], include)
                self.assertTrue(pair[side]["declaration"]["byteOffset"])
        self.assertEqual((row["pairs"][0]["left"]["element"], row["pairs"][0]["right"]["element"]), (2, 5))

    def test_named_comparisons_reuse_only_the_source_shape(self):
        key = "named_inputs"
        text = ("# 色板\ndef shade(**options):\n    pass\n"
                "def sample():\n    return §shade(brightness=4567, contrast=2843)§\n")
        v, span = selected("a.py", text)
        first = dict(name="brightness", required=True)
        req = dict(target=offset(text,"shade"), parameter=offset(text,"options"),
                   keys=[first, dict(name="size", required=True)], closed=True, unique=True)
        def ask(**update):
            return assess(v, span, key, **dict(req, **update))
        before = v.at(*span, facts=key)
        self.assertFalse(before["facts"][key]["complete"])
        a = ask()
        info = summary(key, a)
        self.assertEqual((info["status"], info["missing"], info["unsupported"]), ("violated", 1, 1))
        for token in ("brightness", "contrast", "4567", "2843"):
            self.assertNotIn(token, json.dumps(rendered(key, a)))
        a["entries"][0].clear()
        self.assertEqual(ask(closed=False, keys=[first])["comparison"]["status"], "satisfied")
        self.assertEqual(summary(key, ask()), info)
        self.assertEqual(v.at(*span, facts=key), before)
        self.assertFalse(ask(target=offset(text,"sample"))["complete"])
        for bad in (dict(keys=[first, first]), dict(keys=[dict(name="a"*129, required=True)]),
                    dict(closed=1), dict(unique="yes"), dict(keys=[dict(name="x", required=1)]),
                    dict(keys=[dict(name="x\0", required=False)]), dict(keys=[first]*33),
                    dict(parameter=dict(req["parameter"], file="a.py"))):
            with self.assertRaises(ValueError):
                ask(**bad)

    def test_named_all_languages_and_guard_replay(self):
        from evaluation.quality import named_inputs as oracle
        questions = oracle.inventory()["rows"]
        original = oracle.run(questions, "module")
        actual = oracle.run(questions, "public", reverse=True)
        self.assertEqual(actual["answers"], original["answers"])
        self.assertEqual(actual["cases"], 168)
        self.assertFalse([k for k in actual["counts"] if not k.endswith(("withheld","satisfied","violated"))])
