"""Only parse the Java text. No compilation or execution."""
import json
import unittest

from evaluation.quality.array_ownership import cases, inventory, run, score
from jstring import Inspector
from jstring.array_ownership import IndependentCopy, describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(view, file, site, source):
    ev = view.evaluator
    node = ev.exact_node(file, *site)
    origin = ev.exact_node(file, *source)
    assert node and origin, ev.source_error(file)
    unit = view._unit(enclosing(node), ev.language_of(file))
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return (flow, file, node, unit), IndependentCopy(file, node, origin)


def _marked(code, *, file="Panel.java", files=None):
    before, reference, middle, target, after = code.replace("§", "~").split("~")
    i, j = len(before.encode()), len((before + reference + middle).encode())
    source = before + reference + middle + target + after
    view = Inspector({file: source, **(files or {})})
    args, contract = _select(view, file, (j, j + len(target.encode())), (i, i + len(reference.encode())))
    return args, contract


def _getter(body, **kwargs):
    return _marked("// 绘制\nclass Panel {private int[] ~palette~=new int[4];"
                   "public int[] draw(){" + body + "}}", **kwargs)


class ArrayOwnershipTests(unittest.TestCase):
    def unknown(self, args, contract):
        fact = describe(*args, contract=contract)
        self.assertFalse(fact["complete"], fact)
        self.assertEqual(fact["identity"], "unknown")
        self.assertEqual(fact["verdict"], "unknown")
        self.assertTrue(fact["reasons"])
        return fact

    def known(self, args, contract, verdict):
        fact = describe(*args, contract=contract)
        self.assertTrue(fact["complete"], fact)
        self.assertEqual(fact["verdict"], verdict)
        self.assertEqual(fact["reasons"], [])
        self.assertEqual(fact["byteOffset"], dict(start=args[2].start_byte, end=args[2].end_byte))
        key = "field" if fact["direction"] == "return" else "parameter"
        self.assertEqual(fact[key]["byteOffset"],
                         dict(start=contract.source.start_byte, end=contract.source.end_byte))
        self.assertEqual(fact["identity"], "same" if verdict == "shared" else "distinct")
        self.assertEqual(fact["copy"], "not-independent" if verdict == "shared" else "proven")
        return fact

    def test_frozen_sites_and_grading(self):
        rows = cases()
        self.assertEqual(inventory(rows)["sha256"],
                         "99296424020fd54a0ed4b7aa3fe1df9624733a9d011d03ee7ff99ea051ff4993")
        report = run()
        self.assertEqual(report["grades"], {
            "return": {"default": {"matched": 19, "abstained": 13},
                       "contract": {"matched": 16, "identity-only": 4, "abstained": 12}},
            "store": {"default": {"matched": 14, "abstained": 13},
                      "contract": {"matched": 13, "identity-only": 2, "abstained": 12}},
        })
        fact = report["rows"][0]["facts"]
        self.assertEqual(score(rows[0], dict(fact, line=0), False), "invalid")
        self.assertEqual(score(rows[0], dict(fact, field={}), False), "wrong-declaration")
        self.assertEqual(score(rows[0], dict(fact, verdict="shared"), False), "invalid")
        self.assertEqual(score(rows[0], dict(fact, identity="distinct", copy="proven"), False), "wrong")
        with self.assertRaises(ValueError):
            inventory(rows + [rows[0]])

    def test_selected_moment_and_original_parameter(self):
        args, rule = _marked("class Bands{private int[] stripe; public void set(int[] ~stripe~){"
                             "int[] a=stripe; stripe=a.clone(); §this.stripe=a§; this.stripe=stripe;}}")
        plain = describe(*args)
        self.assertNotIn("verdict", plain)
        fact = self.known(args, rule, "shared")
        self.assertNotEqual(fact["field"], fact["parameter"])
        self.assertNotIn("stripe", json.dumps(fact))
        fact["evidence"].clear()
        fact["field"].clear()
        self.assertEqual(describe(*args), plain)
        self.known(args, rule, "shared")
        self.known(*_getter("int[] a=palette.clone(); palette=a; §return a;§"), "shared")

    def test_late_assignment_and_alias_rebinding(self):
        self.known(*_getter("int[] a; a=this.palette; §return a.clone();§"), "satisfied")
        self.known(*_getter("var a=palette.clone(); a=palette; §return a;§"), "shared")
        self.known(*_getter("int a[]=palette, b[]=a.clone(); a=b; §return a.clone();§"), "satisfied")
        self.unknown(*_getter("int[] a; §return a;§"))
        self.unknown(*_getter("int[] palette=palette; §return palette;§"))

    def test_all_primitive_components_and_explicit_qualifier(self):
        for kind in ("char", "short", "long", "int", "byte", "float", "double", "boolean"):
            with self.subTest(kind=kind):
                args, rule = _marked(f"class T{{private {kind} ~row~[]=new {kind}[1];"
                                     f"public {kind}[] plot({kind}[] row){{"
                                     "§return (this.row).clone();§}}")
                fact = self.known(args, rule, "satisfied")
                self.assertTrue(any(e["role"] == "copy" for e in fact["evidence"]))

    def test_distinct_does_not_imply_copy(self):
        for body in ("§return new int[]{3,4};§", "int[] old=palette; palette=old.clone(); §return old;§",
                     "int[] old=palette.clone(); palette=palette.clone(); §return old;§"):
            with self.subTest(body=body):
                args, rule = _getter(body)
                plain = describe(*args)
                self.assertTrue(plain["complete"])
                self.assertEqual(plain["identity"], "distinct")
                self.assertEqual(plain["copy"], "unproven")
                compared = describe(*args, contract=rule)
                self.assertFalse(compared["complete"])
                self.assertEqual(compared["identity"], "distinct")
                self.assertEqual(compared["verdict"], "unknown")
                self.assertTrue(compared["reasons"])

    def test_copy_requires_standard_provider_and_exact_source_length(self):
        body = "§return java.util.Arrays.copyOf(palette,palette.length);§"
        fact = self.known(*_getter(body), "satisfied")
        self.assertIn("standard java.util.Arrays", fact["assumptions"])
        self.unknown(*_getter(body, files={"More.java": "class More{}"}))
        self.unknown(*_getter(body.replace("java.util.", "")))
        self.unknown(*_getter("int[] a=new int[4]; §return java.util.Arrays.copyOf(palette,a.length);§"))
        self.unknown(*_marked("class Grid{private int[] ~palette~=new int[2];"
                              "public int[] paint(Pen java){" + body + "}}"))
        self.unknown(*_marked("import java.util.Arrays; class Grid{private Pen Arrays;"
                              "private int[] ~a~=new int[1];public int[] shade(){"
                              "§return Arrays.copyOf(a,a.length);§}}"))

    def test_unresolved_shapes_and_non_normal_values(self):
        for body in ("§return new int[-1];§", "§return null;§",
                     "§return palette.length==1 ? palette : palette.clone();§",
                     "palette[1]=3; §return palette.clone();§", "return §palette.clone()§;",
                     "int[] a=palette; §a=palette.clone()§; return a;",
                     "synchronized(this){§return palette;§}"):
            with self.subTest(body=body):
                self.unknown(*_getter(body))
        self.unknown(*_marked("class Grid{private final int[] ~a~=null;"
                              "public int[] shade(){§return a;§}}"))
        self.unknown(*_marked("class Grid{private static int[] ~a~=new int[1];"
                              "public static int[] shade(){§return a;§}}"))
        self.unknown(*_marked("function draw(~tones~){§return tones;§}", file="Grid.js"))

    def test_snapshot_and_contract_must_match_both_nodes(self):
        file = "Grid.java"
        src = "class Grid{private int[] bar=new int[1];public int[] paint(){return bar.clone();}}"
        site = (src.index("return"), src.rindex(";") + 1)
        origin = (src.index("bar"), src.index("bar") + 3)
        old = Inspector({file: src})
        then, stale = _select(old, file, site, origin)
        current = old.updated({file: src.replace("[1]", "[2]")})
        now, rule = _select(current, file, site, origin)
        self.known(then, stale, "satisfied")
        for contract in (stale, {}, IndependentCopy("Else.java", rule.site, rule.source),
                         IndependentCopy(file, stale.site, rule.source),
                         IndependentCopy(file, rule.site, stale.source),
                         IndependentCopy(file, rule.site, rule.site)):
            self.unknown(now, contract)
        self.unknown((now[0], file, then[2], then[3]), stale)
        self.known(now, rule, "satisfied")
        self.known(then, stale, "satisfied")

    def test_budgets_return_no_decision(self):
        for body in ("palette=palette;" * 65 + "§return palette;§",
                     "§return palette" + ".clone()" * 20 + ";§",
                     "int[] " + ",".join(f"a{i}=palette" for i in range(64)) + ";§return palette;§"):
            args, rule = _getter(body)
            fact = self.unknown(args, rule)
            self.assertIn("limit", fact["reasons"][0])
            self.assertLessEqual(len(fact["evidence"]), 64)


if __name__ == "__main__":
    unittest.main()
