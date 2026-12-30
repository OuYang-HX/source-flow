"""Argument positions of drawing calls, parsed as text and never executed."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from importlib.util import find_spec
import json
import unittest

from evaluation.quality import argument_slots as oracle
from jstring import Inspector
from jstring.argument_slots import SlotContract, describe
from jstring.structure import enclosing


def _point(view, file, span):
    ev = view.evaluator
    node = ev.exact_node(file, **span)
    assert node is not None, (file, ev.source_error(file), span)
    return view._ensure_flow(), file, node, view._unit(enclosing(node), ev.language_of(file))


def _bind(view, row):
    file, request = row["file"], row["contract"]
    args = _point(view, file, row["selection"])

    def at(span):
        return view.evaluator.exact_node(file, **span)

    return args, SlotContract(file, args[2], at(request["target"]), tuple(map(at, request["required"])),
                              request["minimum"], request["maximum"])


def _sample(text, ext="js"):
    left, expr, right = text.split("@")
    file = "Canvas." + ext
    view = Inspector({file: left + expr + right})
    return _point(view, file, dict(start=len(left.encode()), end=len((left + expr).encode())))


def _read(actual, signature="...slots", *, prefix="", inputs="", after=""):
    return describe(*_sample(f"function color({signature}){{return 1;}}"
                             f"function canvas({inputs}){{{prefix} return @color({actual})@; {after}}}"))


class ArgumentSlotsTests(unittest.TestCase):
    def unknown(self, result):
        self.assertIs(result["complete"], False, result)
        self.assertTrue(result["reasons"])
        self.assertEqual(result["shape"], "unknown")
        for field in ("minArgs", "maxArgs", "target", "call", "comparison", "written", "count"):
            self.assertIsNone(result[field])
        for field in ("arguments", "parameters", "groups", "assumptions", "issues", "extras"):
            self.assertEqual(result[field], [])

    def test_registered_observations(self):
        data = oracle.inventory()
        self.assertEqual(len(data["rows"]), 208)
        self.assertEqual(len({row["source"] for row in data["rows"]}), 112)
        self.assertEqual(sum(len(q["arguments"]) for q in data["answers"].values() if q), 492)
        if find_spec("tree_sitter_arkts") is None:
            for row in data["rows"]:
                if row["lang"] == "arkts":
                    continue
                label = data["answers"][row["key"]]
                view = Inspector({row["file"]: row["source"]})
                answer = oracle._query(view, row)
                required = oracle._query(view, row, required=True)
                self.assertEqual(oracle.classify(row, label, answer, required),
                                 "exact" if label else "protected", row["key"])
            return
        result = oracle.measure()
        self.assertEqual(result["grades"], {"exact": 160, "protected": 48})
        self.assertEqual(result["shape"], {"compatible": 138, "incompatible": 22})
        self.assertEqual(result["comparison"], {"satisfied": 87, "violated": 63, "unknown": 10})

    def test_sparse_positions_and_trailing_commas(self):
        for left in range(5):
            for right in range(4):
                array = "[" + "," * left + "4" + "," * (right + 1) + "]"
                with self.subTest(array=array):
                    fact = _read(f"7, ...{array}, 9,")
                    self.assertTrue(fact["complete"], fact)
                    self.assertEqual((fact["written"], fact["count"]), (3, left + right + 3))
                    self.assertEqual([arg["kind"] for arg in fact["arguments"]],
                                     ["direct"] + ["hole"] * left + ["expanded"] + ["hole"] * right + ["direct"])
                    if left + right:
                        self.assertTrue(any("indexed" in s for s in fact["assumptions"]))
        fact = _read("...[], ...[...[1], 2], ...[], [3,4]")
        self.assertEqual([g["arguments"] for g in fact["groups"]], [[], [0, 1], [], [2]])
        self.assertEqual(fact["parameters"][0]["arguments"], [0, 1, 2])
        packed = _read("[1,,3]")
        self.assertEqual(packed["count"], 1)
        self.assertFalse(any("indexed" in s for s in packed["assumptions"]))

    def test_placeholders_shadowing_and_unknown_values(self):
        for actual, setup, inputs, marker, binding in (
            ("undefined", "", "", True, "default"),
            ("(void 123)", "", "", True, "default"),
            ("null", "", "", False, "bound"),
            ("undefined", "const undefined = 7;", "", False, "bound"),
            ("undefined", "const undefined = point;", "point", None, "uncertain"),
            ("point", "const point = void 2;", "", True, "default"),
            ("width", "", "width", None, "uncertain"),
        ):
            with self.subTest(actual=actual, setup=setup):
                fact = _read(actual, "ink=5", prefix=setup, inputs=inputs)
                self.assertTrue(fact["complete"], fact)
                self.assertIs(fact["arguments"][0]["undefined"], marker)
                self.assertEqual(fact["parameters"][0]["binding"], binding)
        self.unknown(_read("undefined", inputs="undefined"))
        self.unknown(_read("undefined", after="const undefined = 7;"))
        self.unknown(_read("undefined", prefix="const undefined = undefined;"))
        self.unknown(_read("width", prefix="const width = undefined; const undefined = 7;"))

    def test_extras_missing_and_positional_shape(self):
        missing = _read("", "x,y=4,...tail")
        self.assertEqual(missing["shape"], "compatible")
        self.assertEqual([p["binding"] for p in missing["parameters"]], ["missing", "default", "empty"])
        extra = describe(*_sample("function color(x){} @color(1,2,3)@;"))
        self.assertEqual((extra["shape"], extra["extras"]), ("compatible", [1, 2]))
        typed = describe(*_sample("function color(x: number = 4, y: number){} @color(1)@;", "tsx"))
        self.assertEqual((typed["minArgs"], typed["maxArgs"], typed["issues"]), (2, 2, ["missingRequired"]))
        rest = describe(*_sample("function color(x: number, ...more: number[]){}"
                                 " function draw(){return @color(1, ...([2,3] as const))@;}", "ts"))
        self.assertEqual(rest["parameters"][1]["arguments"], [1, 2])
        self.assertIsNone(rest["maxArgs"])

    def test_contract_identity_and_detachment(self):
        row, _ = oracle._example("javascript", ("check", "pdr", (4, "undefined", 5), (0, 1), 3, 4))
        files = {row["file"]: row["source"]}
        args, c = _bind(Inspector(files), row)
        _, stale = _bind(Inspector(files), row)
        with self.assertRaises(FrozenInstanceError):
            c.file = "Alt.js"
        self.assertNotIn("palette", repr(c))
        ordinary = describe(*args)
        self.assertNotIn("column", json.dumps(ordinary))
        self.assertIsNone(ordinary["comparison"])
        checked = describe(*args, contract=c)
        self.assertEqual(checked["comparison"]["placeholders"], [1])
        self.assertEqual(checked["comparison"]["status"], "violated")
        other = replace(c, required=c.required[:1])
        self.assertEqual(describe(*args, contract=other)["comparison"]["status"], "satisfied")
        looser = replace(c, required=(), maximum=None)
        self.assertEqual(describe(*args, contract=looser)["comparison"]["count"], "in-range")
        reordered = replace(c, required=c.required[::-1])
        self.assertEqual(describe(*args, contract=reordered), checked)
        checked["arguments"][0]["byteOffset"].clear()
        checked["parameters"][0]["arguments"].clear()
        checked["groups"].clear()
        self.assertEqual(describe(*args), ordinary)
        rest = args[0].ev.exact_node(c.file, **ordinary["parameters"][-1]["byteOffset"])
        for invalid in ({}, stale, replace(c, target=c.node), replace(c, target=stale.target),
                        replace(c, node=c.target), replace(c, file="Alt.js"), replace(c, required=(rest,)),
                        replace(c, required=list(c.required)), replace(c, required=c.required[:1] * 2),
                        replace(c, required=stale.required), replace(c, maximum=2), replace(c, maximum=True),
                        replace(c, minimum=-1), replace(c, minimum=False), replace(c, maximum=2**53)):
            self.unknown(describe(*args, contract=invalid))

    def test_repeated_source_edit_and_eviction(self):
        row, _ = oracle._example("javascript", ("repeat", "pr", ("vector", "vector"), (0,), 4, 4))
        view = Inspector({row["file"]: row["source"]})
        args, c = _bind(view, row)
        first = describe(*args, contract=c)
        a, b = first["arguments"][0], first["arguments"][2]
        self.assertEqual(a["byteOffset"], b["byteOffset"])
        self.assertNotEqual(a["writtenIndex"], b["writtenIndex"])
        edited = deepcopy(row)
        edited["source"] = row["source"].replace("[13, 17]", "[13    ]")
        files = {row["file"]: edited["source"]}
        fresh, current = _bind(view.updated(files), edited)
        cold, request = _bind(Inspector(files), edited)
        self.unknown(describe(*fresh, contract=c))
        self.assertEqual(describe(*fresh, contract=current), describe(*cold, contract=request))
        self.assertEqual(describe(*fresh)["count"], 2)
        self.assertEqual(describe(*args, contract=c), first)
        source = "function ink(x){return x;}\n" + "".join(
            f"function draw{i}(){{return ink({i});}}\n" for i in range(34))
        cache = Inspector({"Tile.js": source})
        for i in [*range(34), 0]:
            expr = f"ink({i})"
            start = source.index(expr)
            params = _point(cache, "Tile.js", dict(start=start, end=start + len(expr)))
            self.assertEqual(describe(*params)["count"], 1)
        self.assertLessEqual(len(cache._ensure_flow()._argument_slots), 32)

    def test_syntax_and_uncertain_expansion(self):
        for actual in (",", "1,,3", ",3", "0_1", "1, ...unknown", "...'abc'", "...new Array(2)", "...create()",
                       "x[0]", "...(values || [])", "...[...[...input]]", "...[1, ...create()]"):
            with self.subTest(actual=actual):
                self.unknown(_read(actual, inputs="input"))
        self.unknown(_read("let", prefix="const let=1;"))
        self.unknown(_read("1", "x,...tail,"))
        self.unknown(_read("...a", prefix="const a=[1,2]; mutate(a);"))
        self.unknown(_read("...a", prefix="let a=[1,2];"))
        self.unknown(_read("1", inputs="color"))
        self.unknown(describe(*_sample("function ink(x){} @ink?.(2)@;")))
        self.unknown(describe(*_sample("function ink(...t: [number, number]){} @ink(2,3)@;", "ts")))
        self.unknown(describe(*_sample("function ink({...x}){} @ink(3)@;")))
        self.unknown(describe(*_sample("def ink(x): return x\n@ink(3)@\n", "py")))

    def test_limits_and_forbidden_witness_changes(self):
        self.assertEqual(_read("...[" + ",".join(["1"] * 64) + "]")["count"], 64)
        self.unknown(_read("...[" + ",".join(["1"] * 65) + "]"))
        self.unknown(_read(",".join(["1"] * 33)))
        self.unknown(_read("...[" * 18 + "1" + "]" * 18))
        row, expected = oracle._example("javascript", ("test", "pp", (("hole", 9),), (0,), 2, 2))
        view = Inspector({row["file"]: row["source"]})
        fact = oracle._query(view, row)
        checked = oracle._query(view, row, required=True)
        self.assertEqual(oracle.classify(row, expected, fact, checked), "exact")
        copy = deepcopy(fact)
        copy["arguments"][0]["kind"] = "direct"
        self.assertEqual(oracle.classify(row, expected, copy, checked), "wrong-arguments")
        checked["comparison"]["placeholders"].clear()
        self.assertEqual(oracle.classify(row, expected, fact, checked), "contract-drift")


if __name__ == "__main__":
    unittest.main()
