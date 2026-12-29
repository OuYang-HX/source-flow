"""Reverse edges and their limits are independent of foldable argument values."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.callers import Callers
from jstring.review import review
from jstring.review_context import context_pages
from jstring.typed_calls import TypedCalls
from tests.test_state_review import record


def ask(files, name, token, *, view=None, first=False):
    raw = files[name].encode() if isinstance(files[name], str) else files[name]
    start = raw.index(token) if first else raw.rindex(token)
    return (view or Inspector(files)).at(name, start, start + len(token), facts="callers")["facts"]["callers"]


def args(files, result):
    for item in result["edges"]:
        pos = item["argumentByteOffset"]
        raw = files[item["callerFile"]]
        yield (item["parameterIndex"], raw[pos["start"]:pos["end"]])


SIZES = {
    "Grid.java": b"""class Grid {
  static int size(int x, int gap){
    int t = gap + 2;
    return t;
  }
}
""",
    "View.java": b"""class View {
  static int swap(int left, int right){
    int width = left;
    return Grid.size(right, width);
  }
  static int layout(){
    return swap(1024607, 12);
  }
}
""",
}


class CallerTests(unittest.TestCase):
    def test_parameter_choice_and_snapshot_ownership(self):
        view = Inspector(SIZES)
        self.assertIsNone(view._callers)
        item = ask(SIZES, "Grid.java", b"t", view=view)
        self.assertTrue(item["complete"], item)
        self.assertEqual(item["scope"], "snapshot-direct")
        self.assertEqual(list(args(SIZES, item)), [(1, b"width"), (0, b"1024607")])
        self.assertEqual([e["depth"] for e in item["edges"]], [1, 2])
        self.assertNotIn("1024607", json.dumps(item))
        item["edges"].clear()
        item["evidence"][0]["byteOffset"].clear()
        with patch.object(view._callers, "_build", side_effect=AssertionError("rebuilt")):
            another = ask(SIZES, "Grid.java", b"t", view=view)
            self.assertEqual(len(another["edges"]), 2)
            self.assertIn("start", another["evidence"][0]["byteOffset"])
        with self.assertRaises(ValueError):
            Callers(Inspector(SIZES).evaluator, view._resolver, view._unit)
        self.assertIsNone(view._dataflow)

    def test_formal_declaration_is_a_valid_explicit_seed(self):
        a = ask(SIZES, "Grid.java", b"gap", first=True)
        self.assertTrue(a["complete"], a)
        self.assertEqual(list(args(SIZES, a)), [(1, b"width"), (0, b"1024607")])

    def test_a_local_overwrite_or_literal_does_not_build_a_reverse_index(self):
        files = {"a.py": b"def pad(width):\n width=5\n return width\n"}
        view = Inspector(files)
        with patch.object(Callers, "_build", side_effect=AssertionError("needless index")):
            for token in (b"width", b"5"):
                result = ask(files, "a.py", token, view=view)
                self.assertTrue(result["complete"], result)
                self.assertFalse(result["indexUsed"])
                self.assertFalse(result["edges"])

    def test_import_renaming_and_different_namespaces(self):
        files = {"a.py": b"def value(x): return x", "b.py": b"def value(x): return x",
                 "c.py": b"from a import value as zoom\nimport b\ndef fill(): return zoom(7)+b.value(2)"}
        for file, token in (("a.py", b"7"), ("b.py", b"2")):
            item = ask(files, file, b"x")
            self.assertTrue(item["complete"], item)
            self.assertEqual(list(args(files, item)), [(0, token)])

    def test_overloads_use_exact_declarations(self):
        raw = b"""class Panel {
            static int measure(int number){return number;}
            static int measure(boolean flag){if(flag)return 2;return 1;}
            static int draw(){return measure(true)+measure(7);}
        }"""
        files = {"Panel.java": raw}
        a = ask(files, "Panel.java", b"number")
        b = ask(files, "Panel.java", b"flag")
        self.assertEqual(list(args(files, a)), [(0, b"7")])
        self.assertEqual(list(args(files, b)), [(0, b"true")])
        self.assertNotEqual(a["edges"][0]["calleeByteOffset"], b["edges"][0]["calleeByteOffset"])

    def test_result_cache_is_bounded_and_tied_to_the_original_snapshot(self):
        rows = ["def value(x): return x"] + [f"def draw{i}(): return {i}" for i in range(150)]
        files = {"a.py": "\n".join(rows)}
        v = Inspector(files)
        for i in range(150):
            pos = files["a.py"].index(f"return {i}\n" if i < 149 else "return 149") + 7
            self.assertTrue(v.at("a.py", pos, pos + len(str(i)), facts="callers")["facts"]["callers"]["complete"])
        self.assertLessEqual(len(v._callers._answers), 128)
        self.assertLessEqual(v._callers._weight, 4096)
        self.assertFalse(ask(files, "a.py", b"x", view=v)["complete"])
        more = {"a.py": files["a.py"] + "\ndef outer(): return value(7)"}
        self.assertTrue(ask(more, "a.py", b"x", view=v.updated(more))["complete"])
        self.assertFalse(ask(files, "a.py", b"x", view=v)["complete"])

    def test_short_circuit_folding_does_not_erase_a_lexical_operand(self):
        raw = b"class A { static boolean f(boolean x){return false && x;} static boolean g(){return f(true);} }"
        item = ask({"A.java": raw}, "A.java", b"false && x")
        self.assertTrue(item["complete"], item)
        self.assertEqual(len(item["edges"]), 1)

    def test_do_not_infer_sources_or_flatten_dynamic_and_recursive_sites(self):
        files = {"a.py": b"def tile(gap): return gap\ndef border(n): return tile(n)\n"
                         b"def draw(tile): return tile(7)"}
        item = ask(files, "a.py", b"gap")
        self.assertFalse(item["complete"])
        self.assertEqual(list(args(files, item)), [(0, b"n")])
        self.assertIn("unresolved direct caller candidate", item["reasons"])
        self.assertIn("no resolved caller in snapshot", item["reasons"])
        files = {"a.py": b"def tile(gap): return gap + tile(gap)\ndef draw(): return tile(4)"}
        item = ask(files, "a.py", b"gap")
        self.assertIn("recursive caller dependency", item["reasons"])
        self.assertCountEqual(list(args(files, item)), [(0, b"gap"), (0, b"4")])

    def test_all_budgets_fail_closed_and_failed_index_is_memoized(self):
        view = Inspector(SIZES)
        resolver = TypedCalls(view.evaluator, unit_for=view._unit)
        view._resolver = resolver
        for key in ("max_files", "max_nodes", "max_calls", "max_depth", "max_edges", "max_work"):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    Callers(view.evaluator, resolver, view._unit, **{key: -1})
                view._callers = Callers(view.evaluator, resolver, view._unit, **{key: 0})
                item = ask(SIZES, "Grid.java", b"t", view=view)
                self.assertFalse(item["complete"])
                self.assertTrue(any("limit" in s for s in item["reasons"]), item)
                with patch.object(view._callers, "_build", side_effect=AssertionError("retry")):
                    self.assertEqual(ask(SIZES, "Grid.java", b"t", view=view), item)

    def test_pr_maps_caller_and_callee_separately_and_keeps_edited_evidence(self):
        query = record(SIZES["Grid.java"], b"t", "Grid.java")
        moved = {**SIZES, "View.java": b"// header\n" + SIZES["View.java"]}
        for file, after, needs in (
                ("View.java", moved["View.java"], False),
                ("Grid.java", b"\n" + SIZES["Grid.java"], False),
                ("View.java", moved["View.java"].replace(b"1024607", b"1024608"), True),
                ("View.java", moved["View.java"].replace(b"width = left", b"width = right"), True)):
            changed = {**SIZES, file: after}
            new = record(changed["Grid.java"], b"t", "Grid.java")
            report = review(SIZES, changed, [new], before_records=[query], captures="WIDTH", facts="callers")
            item, = report["items"]
            self.assertIs(item["needsReview"], needs, item["reasons"])
            page = next(context_pages(report))
            self.assertNotIn(b"1024607", page)
            self.assertNotIn(b"right", page)
            rows = json.loads(page)["items"]
            self.assertEqual(len(rows), int(needs))
            if needs:
                self.assertEqual(rows[0]["after"]["facts"]["callers"]["depth"], 2)
