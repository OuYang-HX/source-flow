"""Source positions only. These Java examples are never compiled or run."""
from dataclasses import replace
import json
import unittest

from evaluation.quality.argument_origins import cases, inventory, run, score
from jstring import Inspector
from jstring.argument_origins import OriginContract, describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


_FILE = "Panel.java"


def _location(view, start_at, length):
    result = view.evaluator.exact_node(_FILE, start_at, start_at + length)
    assert result, view.evaluator.source_error(_FILE)
    return result


def _select(view):
    ev = view.evaluator
    data = ev.root_of(_FILE).text
    name = _location(view, data.index(b"plot("), 4)
    caller = _location(view, data.index(b"paint("), 5)
    start = data.index(b"plot(", caller.end_byte)
    call = _location(view, start, data.index(b";", start) - start)
    unit = view._unit(enclosing(call), "java")
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)

    def parameters(method):
        return [p.child_by_field_name("name") for p in
                method.parent.child_by_field_name("parameters").named_children]

    pairs = tuple(zip(parameters(name), parameters(caller)))
    return (flow, _FILE, call, unit), OriginContract(_FILE, call, name, pairs)


def _panel(written="u,v", prefix="", *, fields="", caller="int u,int v", target="int x,int y",
           after="", extra="", files=None):
    source = ("// 图层\nclass Panel{" + fields + " static void plot(" + target + "){}"
              " static void paint(" + caller + "){" + prefix + "plot(" + written + ");" + after + "}"
              + extra + "}")
    return _select(Inspector({_FILE: source, **(files or {})}))


class ArgumentOriginTests(unittest.TestCase):
    def compare(self, args, rule, verdict):
        result = describe(*args, contract=rule)
        self.assertEqual(result["verdict"], verdict, result)
        self.assertIs(result["complete"], verdict != "unknown")
        self.assertIs(bool(result["reasons"]), verdict == "unknown")
        self.assertEqual(result["call"]["byteOffset"], dict(start=args[2].start_byte, end=args[2].end_byte))
        return result

    def test_frozen_inventory_and_all_predictions(self):
        rows = cases()
        self.assertEqual(inventory(rows)["sha256"],
                         "2eb49eef20ca58385448e0bd06c6324d5ad215c71dc8a1f79e5d622df54860fa")
        report = run()
        for group, count in (("order", 20), ("variable-java", 16), ("fixed", 12)):
            for method in ("plain", "contract"):
                self.assertEqual(report["grades"][group][method], {"matched": count})
                self.assertEqual(report["grades"]["open"][method], {"abstained": 3, "partial": 10})
        self.assertEqual(report["knownSlots"], {"plain": 112, "contract": 112})
        with self.assertRaises(ValueError):
            inventory(rows + [rows[0]])
        row, fact = rows[0], report["rows"][0]["plain"]
        self.assertEqual(score(row, dict(fact, verdict="matched"), False)[0], "invalid")
        self.assertEqual(score(row, dict(fact, target={}), False)[0], "wrong-declaration")
        a, b = fact["arguments"]
        self.assertEqual(score(row, dict(fact, arguments=[b, a]), False)[0], "wrong-position")
        self.assertEqual(score(row, dict(fact, arguments=[dict(a, origin=b["origin"]), b]), False)[0],
                         "wrong-origin")
        self.assertEqual(score(row, dict(fact, arguments=[dict(a, path=[]), b]), False)[0], "invalid")

    def test_contract_identity_and_pair_order(self):
        args, rule = _panel("azure,saffron", caller="int azure,int saffron")
        plain = describe(*args)
        self.assertTrue(plain["complete"])
        self.assertNotIn("verdict", plain)
        self.assertNotIn("azure", json.dumps(plain))
        self.assertNotIn("expected", plain["arguments"][0])
        (x, a), (y, b) = rule.pairs
        self.compare(args, replace(rule, pairs=((y, b), (x, a))), "matched")
        self.compare(args, replace(rule, pairs=((x, b), (y, a))), "permuted")
        changed = self.compare(args, replace(rule, pairs=((x, a), (y, a))), "different")
        changed["arguments"][0]["path"].clear()
        changed["arguments"][1]["expected"].clear()
        self.assertEqual(describe(*args), plain)
        self.compare(args, rule, "matched")

    def test_unchanged_types_and_reaching_copies(self):
        args, rule = _panel("third,v", "int hold=u; u=v; int third; if(flag)third=hold;else third=hold;",
                            caller="int u,int v,boolean flag", after="third=v;")
        result = self.compare(args, rule, "matched")
        writes = [n for n in result["arguments"][0]["path"] if n["role"] == "write"]
        self.assertEqual(len(writes), 3)
        self.assertTrue(all(n["byteOffset"]["start"] < args[2].start_byte for n in writes))
        self.compare(*_panel("u,u"), "duplicate")
        self.compare(*_panel("v,u", caller="double u,double v", target="double x,double y"), "permuted")

    def test_fixed_sites_of_identical_value(self):
        args, rule = _panel("first,second", "int first=7;int second=7;")
        data = args[0].ev.root_of(_FILE).text
        a, b = [args[0].ev.exact_node(_FILE, start, start + 1) for start in (data.index(b"7"), data.rindex(b"7"))]
        (x, _), (y, _) = rule.pairs
        self.compare(args, replace(rule, pairs=((x, a), (y, b))), "matched")
        self.compare(args, replace(rule, pairs=((x, b), (y, a))), "permuted")
        self.compare(args, replace(rule, pairs=((x, a), (y, a))), "different")
        self.compare(args, replace(rule, pairs=((x, a.parent.child_by_field_name("name")), (y, b))), "unknown")

    def test_partial_evidence_is_not_a_global_role_judgment(self):
        for args, rule in (
            _panel("v,q", "int q=v;if(flag)q=u;", caller="int u,int v,boolean flag"),
            _panel("v,q", "int q=(Integer)u;"),
            _panel("v,q", "int q=(int)u;"),
            _panel("v,q", "int q=u+0;"),
            _panel("v,q", "int q=u;q+=1;"),
            _panel("v,q", fields="static int q=3;"),
            _panel("v,q", fields="static final int q=1+2;"),
            _panel("v,q", caller="int u,int v,byte q"),
        ):
            with self.subTest(location=args[2].start_byte):
                result = self.compare(args, rule, "unknown")
                first, second = result["arguments"]
                self.assertTrue(first["complete"])
                self.assertFalse(first["matches"])
                self.assertIsNone(second["origin"])
                self.assertIsNone(second["matches"])
                self.assertTrue(second["reasons"])

    def test_bad_contracts_cannot_choose_an_origin(self):
        args, rule = _panel(extra="static void other(){int a=2;}")
        (x, a), (y, b) = rule.pairs
        ev = args[0].ev
        start = ev.root_of(_FILE).text.index(b"2;")
        literal = ev.exact_node(_FILE, start, start + 1)
        for spec in (
            True, {}, replace(rule, file="Else.java"), replace(rule, call=rule.target),
            replace(rule, target=rule.target.parent), replace(rule, pairs=list(rule.pairs)),
            replace(rule, pairs=()), replace(rule, pairs=rule.pairs * 32),
            replace(rule, pairs=((x, a), (x, b))), replace(rule, pairs=((x, b), (y, x))),
            replace(rule, pairs=((x, a), (y, literal))), replace(rule, pairs=((x, a), (y, args[2]))),
            replace(rule, pairs=((x, a), None)),
        ):
            self.assertEqual(self.compare(args, spec, "unknown")["arguments"], [])
        self.compare(args, rule, "matched")

    def test_snapshot_anchor_checks_and_aliased_lookups(self):
        source = "class Panel{static void plot(int x,int y){} static void paint(int u,int v){plot(u,v);}}"
        old = Inspector({_FILE: source})
        then, stale = _select(old)
        current = old.updated({_FILE: source.replace("plot(u,v)", "plot(v,u)")})
        now, fresh = _select(current)
        for spec in (stale, replace(fresh, target=stale.target), replace(fresh, call=stale.call),
                     replace(fresh, pairs=stale.pairs),
                     replace(fresh, pairs=((fresh.pairs[0][0], stale.pairs[0][1]), fresh.pairs[1]))):
            self.compare(now, spec, "unknown")
        self.compare(then, stale, "matched")
        self.compare(now, fresh, "permuted")
        self.compare((now[0], _FILE, then[2], then[3]), stale, "unknown")
        self.compare(*_panel("v,u", fields="static final int u=4,v=4;"), "permuted")

    def test_absence_ambiguity_and_unsupported_signatures(self):
        for args, rule in (
            _panel("u"),
            _panel("u,v", extra="static void plot(int a){}"),
            _panel("u,v", caller="Object u,Object v", target="Object x,Object y"),
            _panel("u,v", caller="int[] u,int[] v", target="int[] x,int[] y"),
            _panel("u,v", files={"Other.java": "class Other {}"}),
        ):
            self.assertEqual(self.compare(args, rule, "unknown")["arguments"], [])

    def test_work_limits_are_local_and_reproducible(self):
        copies = "int z0=u;" + "".join(f"int z{i}=z{i-1};" for i in range(1, 22))
        args, rule = _panel("z21,v", copies)
        result = self.compare(args, rule, "unknown")
        self.assertIn("limit", result["reasons"][0])
        self.assertTrue(result["arguments"][1]["matches"])
        self.assertEqual(self.compare(args, rule, "unknown"), result)
        many = "".join(f"int z{i}=u;" for i in range(132))
        self.assertEqual(self.compare(*_panel("u,v", many), "unknown")["arguments"], [])


if __name__ == "__main__":
    unittest.main()
