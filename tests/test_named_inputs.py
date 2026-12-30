"""Drawing-call input shape only. No sample is executed or imported."""
from collections import Counter
from dataclasses import replace
import json
import unittest

from evaluation.quality import named_inputs as oracle
from jstring import Inspector
from jstring.named_inputs import describe
from jstring.structure import enclosing


def _setup(row, old=None):
    file = row["file"]
    source = {file: row["source"]}
    view = Inspector(source) if old is None else old.updated(source)
    req = oracle._request(view, row)
    unit = view._unit(enclosing(req.node), view.evaluator.language_of(file))
    return view, (view._ensure_flow(), file, req.node, unit), req


def _case(text, ext="js", **kwargs):
    return oracle._case(ext, "extra", text, **kwargs)


def _answer(row):
    _, args, req = _setup(row)
    return describe(*args, contract=req)


class NamedInputTests(unittest.TestCase):
    def unknown(self, fact):
        self.assertIs(fact["complete"], False, fact)
        self.assertTrue(fact["reasons"])
        self.assertEqual(fact["stage"], "unknown")
        for key in ("comparison", "effective", "target", "call", "parameter"):
            self.assertIsNone(fact[key])
        for key in ("entries", "duplicates", "collapsed", "assumptions"):
            self.assertEqual(fact[key], [])

    def test_inventory_and_proofs(self):
        data = oracle.inventory()
        self.assertEqual(data["cases"], 168)
        marks = Counter()
        for row in data["rows"]:
            with self.subTest(file=row["file"], family=row["family"]):
                fact = _answer(row)
                mark = oracle._grade(row, fact)
                marks[mark] += 1
                if row["expected"] is None:
                    self.unknown(fact)
                    self.assertEqual(mark, "withheld")
                else:
                    self.assertEqual(mark, row["expected"]["comparison"]["status"], fact)
        self.assertEqual(marks, {"withheld": 75, "satisfied": 43, "violated": 50})

    def test_python_collection_order_is_not_site_order(self):
        row = _case("**{'w': 1, 'h': 2, 'w': 3}, **{'h': 4}", "py", keys=(("h", True), ("w", True)))
        fact = _answer(row)
        self.assertEqual(fact["stage"], "expansion")
        self.assertIsNone(fact["effective"])
        self.assertEqual(fact["duplicates"], [[0, 2]])
        self.assertEqual([e["keyIndex"] for e in fact["entries"]], [0, 1, 0])
        self.assertEqual(len(fact["collapsed"]), 1)
        offsets = [e["value"]["byteOffset"] for e in fact["entries"]]
        self.assertEqual([row["source"].encode()[s["start"]:s["end"]] for s in offsets], [b"2", b"3", b"4"])
        # Python syntax errors take priority over mapping conflicts.
        fact = _answer(_case("w=1, **{'w': 3}, w=2", "py", unique=False, closed=False, keys=()))
        self.assertEqual(fact["stage"], "syntax")
        self.assertEqual(fact["duplicates"], [[0, 1, 2]])
        self.assertIsNone(fact["effective"])
        self.assertEqual(fact["comparison"]["duplicates"], [])

    def test_property_layers_and_plain_own_keys(self):
        row = _case("{...{...{x: 1}, x: 2, y: 3}, x: 4, ['__proto__']: 5}",
                    keys=(("x", True), ("y", True), ("__proto__", True)))
        fact = _answer(row)
        self.assertEqual(len(fact["collapsed"]), 1)
        self.assertEqual(fact["duplicates"], [[0, 2]])
        self.assertEqual(fact["effective"], [1, 2, 3])
        self.assertEqual([e["keyIndex"] for e in fact["entries"]], [0, 1, 0, 2])
        self.assertEqual(fact["comparison"]["missing"], [])
        self.unknown(_answer(_case("{...{__proto__: null}}")))
        self.unknown(_answer(_case("{...{[extras]: 1}}")))
        self.unknown(_answer(_case("...extras, {width: 1}")))

    def test_spelling_and_limits(self):
        for ext in ("js", "ts", "tsx"):
            answer = _answer(_case("{0: 1, ['0']: 2, '00': 3}", ext, keys=(("0", True), ("00", True))))
            self.assertEqual(answer["duplicates"], [[0, 1]])
            for key in ("9007199254740992", "0x01", "01", "1.0", "1n"):
                self.unknown(_answer(_case("{" + key + ": 3}", ext)))
        self.assertTrue(_answer(_case("{..."*6 + "{}" + "}"*6))["complete"])
        self.unknown(_answer(_case("{..."*7 + "{}" + "}"*7)))
        self.assertTrue(_answer(_case("{'" + "字"*42 + "': 1}"))["complete"])
        self.unknown(_answer(_case("{'" + "字"*43 + "': 1}")))
        self.unknown(_answer(_case("**{'" + "字"*43 + "': 1}", "py")))
        self.unknown(_answer(_case("{}", before="/*" + "x"*131072 + "*/")))
        self.unknown(_answer(_case("{width: [" + "1,"*300 + "]}")))

    def test_malformed_requirement_and_snapshot_identity(self):
        view, args, c = _setup(_case("{width:1}"))
        self.unknown(describe(*args))
        for bad in (None, {}, replace(c, file="other.js"), replace(c, parameter=c.node),
                    replace(c, target=c.parameter), replace(c, node=c.parameter), replace(c, closed=1),
                    replace(c, unique="true"), replace(c, target=None)):
            self.unknown(describe(*args, contract=bad))
        for keys in ([("x", True)], (["x", True],), (("x", 1),), ((0, True),), (("x",),),
                     (("x", True), ("x", False)), (("x\0y", True),), (("\ud800", True),),
                     tuple((str(i), True) for i in range(33)), (("x"*129, True),)):
            self.unknown(describe(*args, contract=replace(c, keys=keys)))
        # Keep every anchor at the same byte offset across the edit.
        row = _case("{other:1}")
        new, current, d = _setup(row, view)
        self.unknown(describe(*current, contract=c))
        self.unknown(describe(*current, contract=replace(d, target=c.target)))
        self.unknown(describe(*current, contract=replace(d, parameter=c.parameter)))
        self.unknown(describe(*args, contract=d))
        self.unknown(describe(*args[:3], current[3], contract=c))
        self.assertEqual(describe(*current, contract=d), _answer(row))
        self.assertEqual(describe(*args, contract=c)["comparison"]["missing"], [1])
        self.assertEqual(describe(*current, contract=d)["comparison"]["missing"], [0, 1])
        self.assertIsNot(view, new)

    def test_distinct_parameter_indices(self):
        view, args, c = _setup(_case("{height: 2}, {width: 1}", formals="base,paint"))
        start = view.evaluator.root_of(c.file).text.index(b"base")
        other = replace(c, parameter=view.evaluator.exact_node(c.file, start, start+4))
        self.assertEqual(describe(*args, contract=c)["comparison"]["missing"], [1])
        self.assertEqual(describe(*args, contract=other)["comparison"]["missing"], [0])
        self.assertEqual(describe(*args, contract=c)["comparison"]["missing"], [1])

    def test_detachment_and_contract_isolation(self):
        _, args, c = _setup(_case("{pencilTone:80513, pencilTone:3}", keys=(("brushName", True),)))
        fact = describe(*args, contract=c)
        self.assertEqual(fact["comparison"]["status"], "violated")
        for literal in ("pencilTone", "80513", "brushName", "frame", "paint"):
            self.assertNotIn(literal, repr(c))
            self.assertNotIn(literal, json.dumps(fact))
        fact["entries"][0]["key"]["byteOffset"]["end"] = -1
        fact["duplicates"][0].clear()
        self.assertEqual(fact["comparison"]["duplicates"], [[0, 1]])
        relaxed = replace(c, closed=False, unique=False, keys=())
        self.assertEqual(describe(*args, contract=relaxed)["comparison"]["status"], "satisfied")
        again = describe(*args, contract=c)
        self.assertEqual(again["comparison"]["unsupported"], [0, 1])
        self.assertEqual(again["duplicates"], [[0, 1]])
        self.assertGreater(again["entries"][0]["key"]["byteOffset"]["end"], 0)

    def test_bounded_snapshot_cache(self):
        text = "frame({width: 1})"
        row = _case("{width: 1}", before="".join(f"function edge{i}(){{return {text};}}\n" for i in range(36)))
        view = Inspector({row["file"]: row["source"]})
        raw, start = row["source"].encode(), 0
        for _ in range(37):
            at = raw.index(text.encode(), start)
            row["selection"] = dict(start=at, end=at+len(text))
            result = oracle._ask(view, row, "module")
            self.assertEqual(result["comparison"]["missing"], [1])
            start = at + 1
        self.assertEqual(len(view._ensure_flow()._named_inputs), 32)


if __name__ == "__main__":
    unittest.main()
