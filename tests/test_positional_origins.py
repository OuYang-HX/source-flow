"""Static Go/Rust contract checks. No execution of the drawing functions."""
from dataclasses import replace
import json
import unittest

from evaluation.quality import positional_origins as protocol
from jstring import Inspector
from jstring.argument_origins import OriginContract
from jstring.positional_origins import describe
from jstring.structure import enclosing


def _point(view, file, token, *, first=False):
    data = view.evaluator.root_of(file).text
    raw = token.encode()
    start = data.index(raw) if first else data.rindex(raw)
    node = view.evaluator.exact_node(file, start, start + len(raw))
    if node is None:
        raise AssertionError("expected an exact teaching position")
    return node


def _query(view, file, token, rule=None):
    node = _point(view, file, token)
    unit = view._unit(enclosing(node), view.evaluator.language_of(file))
    return describe(view._ensure_flow(), file, node, unit, contract=rule)


class PositionalOrigins(unittest.TestCase):
    def test_frozen_group_and_slot_contracts(self):
        report = protocol.run("candidate")
        self.assertEqual((report["inventory"]["calls"], report["inventory"]["distinct"]), (103, 103))
        self.assertEqual((report["inventory"]["slots"], report["inventory"]["knownSlots"]), (220, 172))
        self.assertEqual(report["knownSlots"], {"plain": 172, "contract": 172})
        for row in report["rows"]:
            with self.subTest(key=row["key"]):
                self.assertIn(row["contractGrade"], {"matched", "partial", "abstained"})
                self.assertEqual(row["plainGrade"], row["contractGrade"])

    def test_same_package_target_anchors_and_stale_contract(self):
        caller, target = "grid/use.go", "grid/pixel.go"
        sources = {caller: "package grid\nfunc move(w,h int) { paint(h,w) }\n",
                   target: "package grid\nfunc paint(left,top int) {}\n"}
        view = Inspector(sources)
        call = "paint(h,w)"
        pairs = tuple((_point(view, target, param), _point(view, caller, source, first=True))
                      for param, source in (("left", "w"), ("top", "h")))
        rule = OriginContract(caller, _point(view, caller, call), _point(view, target, "paint"), pairs)
        plain = _query(view, caller, call)
        self.assertTrue(plain["complete"], plain)
        self.assertNotIn("verdict", plain)
        self.assertEqual(plain["target"]["file"], target)
        self.assertTrue(all(a["parameter"]["file"] == target and a["origin"]["file"] == caller
                            for a in plain["arguments"]))
        self.assertEqual(_query(view, caller, call, rule)["verdict"], "permuted")
        self.assertEqual(_query(view, caller, call, replace(rule, pairs=pairs[::-1]))["verdict"], "permuted")
        self.assertEqual(_query(view, caller, call, replace(rule, pairs=(pairs[0],) * 2))["verdict"], "unknown")
        self.assertEqual(_query(Inspector(sources), caller, call, rule)["verdict"], "unknown")
        changed = view.updated({**sources, "grid/more.go": sources[target]})
        self.assertFalse(_query(changed, caller, call)["complete"])
        self.assertEqual(_query(view, caller, call), plain)

    def test_same_source_on_both_arms_and_reassignment(self):
        file = "grid.rs"
        source = ("fn pixel(x:i32, y:i32) {} "
                  "fn line(left:i32, right:i32, flag:bool) { let temp:i32; "
                  "if flag { temp = left; } else { temp = left; } pixel(temp,right); }")
        for data, complete in ((source, True), (source.replace("else { temp = left", "else { temp = right"), False)):
            with self.subTest(complete=complete):
                view = Inspector({file: data})
                answer = _query(view, file, "pixel(temp,right)")
                self.assertEqual(answer["complete"], complete)
                first, second = answer["arguments"]
                self.assertTrue(second["complete"])
                if complete:
                    roles = [p["role"] for p in first["path"]]
                    self.assertEqual((roles.count("write"), roles.count("parameter")), (2, 1))
                else:
                    self.assertIsNone(first["origin"])
                    self.assertEqual(first["path"], [])
                self.assertNotIn("temp", json.dumps(answer))

    def test_no_implicit_zero_anchor_or_unrelated_constant(self):
        file = "grid.go"
        source = ("package grid\nfunc point(x,y int) {}\n"
                  "func paint(edge int) { var n int; point(n,edge); n=7 }\n")
        view = Inspector({file: source})
        first, second = _query(view, file, "point(n,edge)")["arguments"]
        self.assertFalse(first["complete"])
        self.assertTrue(second["complete"])
        call = _point(view, file, "point(n,edge)")
        pairs = ((_point(view, file, "x"), _point(view, file, "7")),
                 (_point(view, file, "y"), _point(view, file, "edge", first=True)))
        rule = OriginContract(file, call, _point(view, file, "point", first=True), pairs)
        answer = _query(view, file, "point(n,edge)", rule)
        self.assertEqual((answer["verdict"], answer["arguments"]), ("unknown", []))

    def test_unreachable_literal_calls_have_no_direction(self):
        for file, src in (("grid.go", "package grid\nfunc dot(x,y int) {}\nfunc mark(){return;dot(1,2)}\n"),
                          ("grid.rs", "fn dot(x:i32,y:i32) {} fn mark(){return;dot(1,2);}")):
            with self.subTest(file=file):
                answer = _query(Inspector({file: src}), file, "dot(1,2)")
                self.assertFalse(answer["complete"])
                self.assertEqual(answer["arguments"], [])

    def test_no_dynamic_or_obscured_binding(self):
        for file, text, call in (
            ("p.go", "package grid\nfunc dot(x,y int) {}\nfunc show(a,b int) { defer dot(a,b) }\n", "dot(a,b)"),
            ("p.go", "package grid\nfunc dot(x int,y ...int) {}\nfunc show(a,b int) { dot(a,b) }\n", "dot(a,b)"),
            ("p.go", "//go:build frame\n\npackage grid\nfunc dot(x,y int) {}\nfunc show(){ dot(1,2) }\n", "dot(1,2)"),
            ("p.rs", "fn dot(x:i32,y:i32) {} fn draw(mut a:i32,b:i32){dot({a=b;a},a);}", "dot({a=b;a},a)"),
            ("p.rs", "#[cfg(test)] fn dot(x:i32,y:i32) {} fn draw(){dot(1,2);}", "dot(1,2)"),
            ("p.rs", "fn dot(x:&i32,y:&i32) {} fn draw(a:&i32,b:&i32){dot(a,b);}", "dot(a,b)"),
        ):
            with self.subTest(file=file, call=call):
                answer = _query(Inspector({file: text}), file, call)
                self.assertFalse(answer["complete"])
                self.assertTrue(answer["reasons"])

    def test_positional_and_primitive_limits(self):
        for arity in (16, 17):
            args = ",".join(str(i) for i in range(arity))
            params = ",".join(f"x{i}:u8" for i in range(arity))
            call = f"stamp({args})"
            view = Inspector({"p.rs": f"fn stamp({params}) {{}} fn show() {{ {call}; }}"})
            self.assertEqual(_query(view, "p.rs", call)["complete"], arity == 16)
        for literal, known in (("255", True), ("256", False), ("0xff", False), ("7u8", False)):
            call = f"stamp({literal})"
            view = Inspector({"p.rs": f"fn stamp(x:u8) {{}} fn show() {{ {call}; }}"})
            self.assertEqual(_query(view, "p.rs", call)["complete"], known)
