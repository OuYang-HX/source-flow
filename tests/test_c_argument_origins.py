"""Offline C11 source checks, with no compiler or runtime."""
from dataclasses import replace
import json
import unittest

from evaluation.quality.c_argument_origins import cases, inventory, run, score
from jstring import Inspector
from jstring.argument_origins import OriginContract
from jstring.c_argument_origins import describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


_FILE = "Art.c"


def _select(view):
    ev = view.evaluator
    source = ev.root_of(_FILE).text
    target = ev.exact_node(_FILE, source.index(b"tile("), source.index(b"tile(") + 4)
    caller = ev.exact_node(_FILE, source.index(b"panel("), source.index(b"panel(") + 5)
    start = source.index(b"tile(", caller.end_byte)
    call = ev.exact_node(_FILE, start, source.index(b";", start))
    unit = view._unit(enclosing(call), "c")
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)

    def params(name):
        items = name.parent.child_by_field_name("parameters").named_children
        return [item.child_by_field_name("declarator") for item in items if item.type == "parameter_declaration"]

    rule = OriginContract(_FILE, call, target, tuple(zip(params(target), params(caller))))
    return (flow, _FILE, call, unit), rule


def _panel(written="u,v", prefix="", *, caller="int u,int v", target="int x,int y",
           header="", suffix="", files=None):
    text = ("// 图案\n" + header + "static void tile(" + target + "){} static void panel(" + caller + "){"
            + prefix + "tile(" + written + ");" + suffix + "}")
    return _select(Inspector({_FILE: text, **(files or {})}))


def _number(args, last=False):
    source = args[0].ev.root_of(_FILE).text
    start = source.rindex(b"7") if last else source.index(b"7")
    return args[0].ev.exact_node(_FILE, start, start + 1)


class CArgumentOriginTests(unittest.TestCase):
    def compare(self, args, rule, expected):
        fact = describe(*args, contract=rule)
        self.assertEqual(fact["verdict"], expected, fact)
        self.assertEqual(fact["complete"], expected != "unknown")
        self.assertEqual(bool(fact["reasons"]), expected == "unknown")
        self.assertEqual(fact["call"]["byteOffset"], dict(start=args[2].start_byte, end=args[2].end_byte))
        return fact

    def test_frozen_c_only_inventory_and_grades(self):
        rows = cases()
        self.assertEqual(inventory(rows)["sha256"],
                         "1371e29e1ae8db7b0000c302b3e45d23bc0986646a86508a345795afe9ba1982")
        result = run()
        self.assertEqual(result["knownSlots"], {"plain": 93, "contract": 93})
        for key in ("plain", "contract"):
            for group, count in (("variable-c", 18), ("order-c", 12), ("fixed-c", 8)):
                self.assertEqual(result["grades"][group][key], {"matched": count})
            self.assertEqual(result["grades"]["open-c"][key], {"partial": 10, "abstained": 5})
        first = result["rows"][0]["contract"]
        self.assertEqual(score(rows[0], dict(first, verdict="permuted"), True)[0], "wrong")
        self.assertEqual(score(rows[0], dict(first, call={}), True)[0], "invalid")
        self.assertEqual(score(rows[0], dict(first, target={}), True)[0], "wrong-declaration")

    def test_same_scalar_type_with_different_spellings(self):
        for incoming, outgoing in (
            ("short", "short int"), ("signed int", "int"), ("unsigned", "unsigned int"),
            ("long", "signed long int"), ("unsigned long long", "unsigned long long int"),
            ("const int", "int"), ("signed char", "signed char"), ("_Bool", "_Bool"),
            ("long double", "long double"),
        ):
            with self.subTest(incoming=incoming, outgoing=outgoing):
                self.compare(*_panel("v,u", caller=f"{incoming} u,{incoming} v",
                                     target=f"{outgoing} x,{outgoing} y"), "permuted")

    def test_shadowing_rebinding_and_detached_evidence(self):
        args, rule = _panel("held,v", "int held=u;{int u=v;held=u;}", suffix="held=u;")
        plain = describe(*args)
        self.assertNotIn("verdict", plain)
        self.assertNotIn("held", json.dumps(plain))
        checked = self.compare(args, rule, "duplicate")
        first, second = checked["arguments"]
        self.assertEqual(first["origin"], second["origin"])
        self.assertTrue(all(p["byteOffset"]["start"] < args[2].end_byte for p in first["path"]))
        checked["arguments"][0]["path"].clear()
        self.assertEqual(describe(*args), plain)
        self.compare(*_panel("saved,v", "int saved=u;u=v;"), "matched")

    def test_equal_literal_sites_and_explicit_role_order(self):
        args, rule = _panel("one,two", "const int one=7,two=7;")
        a, b = _number(args), _number(args, True)
        (x, _), (y, _) = rule.pairs
        self.compare(args, replace(rule, pairs=((y, b), (x, a))), "matched")
        self.compare(args, replace(rule, pairs=((x, b), (y, a))), "permuted")
        self.compare(args, replace(rule, pairs=((x, b), (y, b))), "different")
        detached, _ = _panel("one,two", "const int one=7,two=7;")
        self.compare(args, replace(rule, pairs=((x, _number(detached)), (y, b))), "unknown")
        args, rule = _panel("u,v", suffix="int post=7;")
        self.compare(args, replace(rule, pairs=((rule.pairs[0][0], _number(args)), rule.pairs[1])), "unknown")

    def test_preserve_proven_positions(self):
        for written, prefix in (
            ("v,32768", ""), ("v,7U", ""), ("v,01", ""), ("v,(int)u", ""),
            ("v,w", "int w; if(u)w=v;else w=u;"), ("v,w", "int w=v^0;"),
        ):
            with self.subTest(expression=written):
                fact = self.compare(*_panel(written, prefix), "unknown")
                left, right = fact["arguments"]
                self.assertFalse(left["matches"])
                self.assertIsNone(right["matches"])
                self.assertIsNone(right["origin"])
        fact = self.compare(*_panel("v,32767"), "different")
        self.assertTrue(fact["arguments"][1]["complete"])

    def test_preprocessing_aliases_and_nonautomatic_storage(self):
        for args, rule in (
            _panel(header="#define BORDER 2\n"),
            _panel(caller="int u,int v,void (*tile)(int,int)"),
            _panel("v,u", caller="const int *u,const int *v", target="const int *x,const int *y"),
            _panel(prefix="const int *ref=&u;"),
            _panel(prefix="volatile int t;"),
            _panel("k,v", prefix="static int k=7;"),
            _panel(target="int x,int y,..."),
            _panel(files={"More.c": "void p(void){}"}),
        ):
            self.assertEqual(self.compare(args, rule, "unknown")["arguments"], [])

    def test_missing_prototype_even_with_comment(self):
        args, _ = _panel("1,2", caller="/* no parameters declared */")
        self.assertFalse(describe(*args)["complete"])
        self.assertTrue(describe(*_panel("1,2", caller="void")[0])["complete"])

    def test_stale_nodes_incomplete_contracts_and_wrong_declarations(self):
        source = "static void tile(int x,int y){} static void panel(int u,int v){tile(u,v);}"
        old = Inspector({_FILE: source})
        then, stale = _select(old)
        args, rule = _select(old.updated({_FILE: source.replace("tile(u,v)", "tile(v,u)")}))
        (x, a), (y, b) = rule.pairs
        for spec in (
            stale, replace(rule, target=stale.target), replace(rule, call=stale.call),
            replace(rule, pairs=stale.pairs), replace(rule, file="Other.c"), False, {},
            replace(rule, pairs=((x, a), (x, b))), replace(rule, pairs=((x, a), (y, x))),
            replace(rule, pairs=rule.pairs[:1]), replace(rule, pairs=rule.pairs * 64),
        ):
            self.assertEqual(self.compare(args, spec, "unknown")["arguments"], [])
        self.compare(then, stale, "matched")
        self.compare(args, rule, "permuted")

    def test_bounded_closure_and_slot_count(self):
        copies = "int n0=u;" + "".join(f"int n{i}=n{i-1};" for i in range(1, 38))
        args, rule = _panel("n37,v", copies)
        result = self.compare(args, rule, "unknown")
        self.assertIn("limit", result["reasons"][0])
        self.assertTrue(result["arguments"][1]["matches"])
        many = "".join(f"int z{i}=u;" for i in range(70))
        self.assertEqual(self.compare(*_panel(prefix=many), "unknown")["arguments"], [])


if __name__ == "__main__":
    unittest.main()
