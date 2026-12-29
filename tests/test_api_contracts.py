"""Only explicit Java text and small classroom manifests. No build or execution."""
import json
import unittest

from evaluation.quality.api_contracts import cases, inventory, run, score
from jstring import Inspector
from jstring.api_contracts import Declaration, Platform, Prohibition, describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _select(view, file, start, end):
    ev = view.evaluator
    node = ev.exact_node(file, start, end)
    assert node and not ev.source_error(file), (file, start, end, ev.source_error(file))
    unit = view._unit(enclosing(node), ev.language_of(file))
    return DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit


def _marked(source, *, files=None, file="Grid.java"):
    before, target, after = source.split("§")
    view = Inspector({file: before + target + after, **(files or {})})
    start = len(before.encode())
    return _select(view, file, start, start + len(target.encode()))


def _resolved(args):
    flow, file, node, _ = args
    target = flow.resolver.resolve(file, node)
    return Declaration(target.file, target.unit)


def _layout(statement="return §fill()§;"):
    return _marked("class Swatch { @Deprecated static int fill(){return 3;} int draw(int v){"
                   + statement + "} }")


class ApiContractTests(unittest.TestCase):
    def unknown(self, args, contract=None):
        fact = describe(*args, contract=contract)
        self.assertFalse(fact["complete"], fact)
        self.assertEqual(fact["verdict"], "unknown")
        self.assertTrue(fact["reasons"])
        self.assertNotIn("missingVersions", fact)
        self.assertNotIn("targetVersions", fact)
        return fact

    def known(self, args, verdict, contract=None):
        fact = describe(*args, contract=contract)
        self.assertTrue(fact["complete"], fact)
        self.assertEqual(fact["verdict"], verdict)
        self.assertEqual(fact["reasons"], [])
        self.assertEqual(fact["byteOffset"], dict(start=args[2].start_byte, end=args[2].end_byte))
        decl = _resolved(args)
        self.assertEqual(fact["declaration"]["file"], decl.file)
        self.assertEqual(fact["declaration"]["byteOffset"],
                         dict(start=decl.node.start_byte, end=decl.node.end_byte))
        return fact

    def test_frozen_questions_and_location_score(self):
        rows = cases()
        self.assertEqual(inventory(rows)["sha256"],
                         "af0fd859061e1f34fedd4ee395416489be14d365f29de61047a497c7a2440e4b")
        report = run("candidate")
        self.assertEqual(report["byQuestion"], {
            "deprecation": {"matched": 12, "abstained": 7},
            "prohibition": {"matched": 8, "abstained": 4},
            "availability": {"matched": 9, "abstained": 10},
        })
        original = report["rows"][0]["fact"]
        self.assertEqual(score(rows[0], dict(original, declaration={})), "wrong-declaration")
        self.assertEqual(score(rows[0], dict(original, question="prohibition")), "invalid")
        self.assertEqual(score(rows[0], dict(original, evidence=original["evidence"][:-1])), "wrong-marker")

    def test_standard_annotation_shadowing_and_positions(self):
        marker = '@java.lang.Deprecated(forRemoval=false,since="1")'
        args = _marked('// 形状\nclass Canvas{ ' + marker + ' static int shade(){return 7;}'
                       ' int cell(){return §shade()§;} }')
        fact = self.known(args, "marked")
        self.assertEqual(fact["question"], "deprecation")
        span = fact["evidence"][-1]["byteOffset"]
        self.assertEqual(args[0].ev.root_of(args[1]).text[span["start"]:span["end"]], marker.encode())
        self.assertNotIn("shade", json.dumps(fact))
        self.unknown(_marked("class Panel { @interface Deprecated {} @Deprecated static int glow(){return 4;}"
                             " int size(){return §glow()§;} }"))
        self.unknown(_marked("class Grid {@Deprecated(extra=true) static int mark(){return 1;}"
                             "int size(){return §mark()§;} }"))
        self.known(_marked("class Grid {static int mark(){return 1;}"
                           "@Deprecated int size(){return §mark()§;} }"), "unmarked")

    def test_contracts_are_independent_and_detached(self):
        args = _layout()
        decl = _resolved(args)
        mark = self.known(args, "marked")
        rule = self.known(args, "not-prohibited", Prohibition((), complete=True))
        self.assertEqual(rule["question"], "prohibition")
        self.assertEqual(rule["evidence"][-1]["entries"], 0)
        self.known(args, "prohibited", Prohibition((decl,), complete=True))
        table = Platform((3, 1), ((decl, 1, True), (decl, 2, False), (decl, 3, True)), complete=True)
        fact = self.known(args, "available", table)
        self.assertEqual(fact["targetVersions"], [1, 3])
        self.assertEqual(fact["missingVersions"], [])
        self.assertEqual(fact["evidence"][-1]["versions"],
                         [dict(version=1, present=True), dict(version=3, present=True)])
        fact["evidence"].clear()
        rule["declaration"].clear()
        self.assertEqual(describe(*args), mark)
        self.known(args, "available", table)

    def test_manifest_coverage_types_and_limits(self):
        args = _layout()
        decl = _resolved(args)
        wrong = Declaration("Elsewhere.java", decl.node)
        rows = ((decl, 1, False), (decl, 2, True))
        for spec in (
            True, {"blocked": [1]}, Prohibition((decl,)), Prohibition((wrong,), True),
            Prohibition((decl, decl), True), Prohibition([decl], True), Prohibition((decl,) * 65, True),
            Platform((1, 2), rows), Platform((), rows, True), Platform((1, 1), rows, True),
            Platform((1, 3), rows, True), Platform((True,), rows, True), Platform((0,), rows, True),
            Platform((1,), rows + ((decl, 2, False),), True), Platform((1,), rows[:1], True),
            Platform((1,), rows + ((decl, 3, 1),), True), Platform((1,), rows + ((wrong, 3, False),), True),
            Platform((1,), rows * 129, True), Platform(tuple(range(1, 34)), rows, True),
        ):
            with self.subTest(kind=type(spec).__name__):
                self.unknown(args, spec)
        fact = self.known(args, "unavailable", Platform((2, 1), rows, True))
        self.assertEqual(fact["missingVersions"], [1])
        self.assertNotIn("missingVersions", self.known(args, "marked"))

    def test_absent_entry_and_partial_other_method(self):
        a = _marked("class Art {static int x(){return 1;} static int y(){return 2;}"
                    " int get(){return §x()§;} }")
        x = _resolved(a)
        root = a[0].ev.root_of(a[1])
        body = root.named_children[0].child_by_field_name("body")
        y = Declaration(a[1], body.named_children[1])
        only_y = ((y, 1, True), (y, 2, True))
        self.unknown(a, Platform((1, 2), only_y, True))
        self.unknown(a, Platform((1,), (*only_y, (x, 1, False)), True))
        self.known(a, "unavailable", Platform((1,), (*only_y, (x, 1, False), (x, 2, True)), True))

    def test_guards_require_separate_analysis(self):
        for statement in (
            "if(v>=2) return §fill()§; return 0;",
            "if(v<2) return 0; return §fill()§;",
            "return v>1 ? §fill()§ : 0;",
            "while(v>1) return §fill()§; return 0;",
            "return (v>=2 && §fill()§>0) ? 1 : 0;",
            "try{return §fill()§;}catch(Exception ex){return 0;}",
        ):
            args = _layout(statement)
            target = _resolved(args)
            self.unknown(args, Platform((1, 2), ((target, 1, False), (target, 2, True)), True))
            self.known(args, "marked")
            self.known(args, "prohibited", Prohibition((target,), True))

    def test_nonexact_missing_or_inaccessible_methods(self):
        for code in (
            "class Pen {private static int width(){return 1;}} class Grid {int w(){return §Pen.width()§;}}",
            "class Grid {static int width(String n){return 1;} int w(){return §width(4)§;}}",
            "class Grid {static int width(int n){return n;} int w(){return §width§(4);}}",
            "class Grid {int w(){return §Pen.width()§;}}",
        ):
            self.unknown(_marked(code))
        self.unknown(_marked("function draw(){return §tone()§;}", file="Grid.js"))

    def test_stale_nodes_and_unrelated_malformed_java(self):
        file, api = "Panel.java", "Paint.java"
        source = "class Panel {int paint(){return Paint.tint();}}"
        method = "class Paint {static int tint(){return 3;}}"
        files = {file: source, api: method}
        old = Inspector(files)
        start, end = source.index("Paint.tint"), source.index("();") + 2
        args = _select(old, file, start, end)
        stale = Prohibition((_resolved(args),), True)
        self.known(args, "prohibited", stale)
        current = old.updated({**files, api: method.replace("3", "5")})
        new_args = _select(current, file, start, end)
        self.unknown(new_args, stale)
        self.known(new_args, "prohibited", Prohibition((_resolved(new_args),), True))
        self.known(args, "prohibited", stale)
        self.unknown(_select(old.updated({**files, "Other.java": "class Other { "}), file, start, end))
        excessive = {f"More{i}.java": f"class More{i} {{}}" for i in range(127)}
        self.unknown(_select(old.updated({**files, **excessive}), file, start, end))


if __name__ == "__main__":
    unittest.main()
