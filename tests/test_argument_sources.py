"""Reverse source paths with plain, synthetic drawing expressions."""
import json
import unittest
from unittest.mock import patch

from evaluation.quality.argument_sources import cases, digest, score
from jstring import Inspector
from jstring.argument_sources import ArgumentSources
from jstring.callers import Callers
from jstring.structure import enclosing


def fixture(files, *, view=None, index=None, **budgets):
    view = view or Inspector(files)
    view._ensure_resolver()
    callers = Callers(view.evaluator, view._resolver, view._unit, **(index or {}))
    return view, ArgumentSources(callers, **budgets)


def selected(view, file, token, first=True):
    raw = view.evaluator.root_of(file).text
    # The small sources in these unit tests start at byte zero.
    start = raw.index(token) if first else raw.rindex(token)
    node = view.evaluator.exact_node(file, start, start + len(token))
    return file, node, view._unit(enclosing(node), view.evaluator.language_of(file))


def query(text, token=b"caption", file="a.py", *, first=True, **budgets):
    v, engine = fixture({file: text}, **budgets)
    return engine.describe(*selected(v, file, token, first))


def terminals(result):
    return [p["terminal"] for p in result["paths"]]


def kinds(result):
    return [t["kind"] for t in terminals(result)]


def raw_at(files, site):
    lo, hi = site["byteOffset"]["start"], site["byteOffset"]["end"]
    return files[site["file"]].encode()[lo:hi]


TWO = 'def place(caption): return caption\ndef top(): return place("sky")\ndef bottom(): return place("sea")'


class ArgumentSourceTests(unittest.TestCase):
    def test_routes_keep_each_caller_and_position_even_for_equal_text(self):
        files = {"panel.py": "def place(padding,caption): return caption",
                 "palette.py": "def place(padding,caption): return padding",
                 "draw.py": ('from panel import place as render\nfrom palette import place\n'
                             'def frame(shade): return render("side", shade)\n'
                             'def upper(): return frame("BRUSH_BLUE_TAG")\n'
                             'def lower(): return frame("BRUSH_BLUE_TAG")\n'
                             'def other(): return place("other", "skip")')}
        view, engine = fixture(files)
        result = engine.describe(*selected(view, "panel.py", b"caption", False))
        self.assertTrue(result["complete"], result)
        self.assertEqual(kinds(result), ["literal", "literal"])
        self.assertEqual([t["site"]["line"] for t in terminals(result)], [4, 5])
        for p in result["paths"]:
            self.assertEqual([s["index"] for s in p["steps"]], [1, 0])
            self.assertEqual([raw_at(files, s["formal"]) for s in p["steps"]], [b"caption", b"shade"])
            self.assertEqual([raw_at(files, s["argument"]) for s in p["steps"]], [b"shade", b'"BRUSH_BLUE_TAG"'])
        for token in ("BRUSH_BLUE_TAG", "caption", "shade", "render"):
            self.assertNotIn(token, json.dumps(result))

    def test_mixed_routes_keep_open_and_opaque_siblings(self):
        result = query('def place(caption): return caption\n'
                       'def draw(tone): return place(tone)\n'
                       'def layer(): return place("sky" + ("+" + "cloud"))\n'
                       'def side(): return place(missing())\n'
                       'def copy(x): return x\n'
                       'def stamp(): return place(copy("small"))')
        self.assertFalse(result["complete"])
        self.assertFalse(result["truncated"])
        self.assertEqual(result["unresolvedSites"], 1)
        self.assertEqual(kinds(result), ["open-parameter", "literal", "literal", "literal",
                                         "opaque-call", "opaque-call"])
        self.assertEqual([p["complete"] for p in result["paths"]], [False, True, True, True, False, False])
        self.assertEqual([[step["index"] for step in p["steps"] if step["kind"] == "concat"]
                          for p in result["paths"][1:4]], [[0], [1, 0], [1, 1]])
        self.assertEqual(terminals(result)[-2]["resolution"], "unresolved")
        self.assertEqual(terminals(result)[-1]["resolution"], "bound")
        self.assertEqual(terminals(result)[-1]["target"]["line"], 5)

    def test_shared_caller_retains_separate_arm_locations(self):
        files = {"a.js": 'export function place(caption) {return caption;}\n'
                         'function frame(swatch, compact){\n'
                         '  if (compact) return place(swatch);\n'
                         '  return place(swatch);\n}\n'
                         'function top(){return frame("sky",true);}\n'
                         'function low(){return frame("sea",true);}\n'}
        view, engine = fixture(files)
        report = engine.describe(*selected(view, "a.js", b"caption"))
        self.assertTrue(report["complete"], report)
        self.assertCountEqual([tuple(s["call"]["line"] for s in p["steps"]) for p in report["paths"]],
                              [(3, 6), (3, 7), (4, 6), (4, 7)])

    def test_dynamic_plus_and_unrelated_unresolved_do_not_close(self):
        plus = query('def place(caption): return caption\ndef draw(x): return place(x+"suffix")')
        self.assertEqual(kinds(plus), ["open-parameter", "literal"])
        for path in plus["paths"]:
            self.assertFalse(path["complete"])
            self.assertEqual(path["steps"][-1]["kind"], "operand")
        result = query(TWO + '\ndef extra(): return outside("sample")')
        self.assertFalse(result["complete"])
        self.assertEqual(result["unresolvedSites"], 1)
        self.assertEqual(kinds(result), ["literal", "literal"])
        self.assertTrue(all(p["complete"] for p in result["paths"]))

    def test_overwrite_and_locals_do_not_require_an_incoming_index(self):
        text = ('def tile(caption, flag):\n caption="sand"\n if flag:\n  caption="cloud"\n'
                ' return caption\ndef draw(): return tile("red", False)')
        with patch.object(Callers, "_build", side_effect=AssertionError("unneeded reverse index")):
            report = query(text, first=False)
        self.assertTrue(report["complete"], report)
        self.assertFalse(report["indexUsed"])
        self.assertIsNone(report["unresolvedSites"])
        self.assertCountEqual([t["site"]["line"] for t in terminals(report)], [2, 4])
        self.assertEqual([p["steps"][0]["kind"] for p in report["paths"]], ["copy", "copy"])

    def test_shadowing_copy_and_unknown_unassigned(self):
        source = ('function place(caption){return caption;}\nfunction draw(){\n'
                  ' let hue="sky";\n { let hue="land"; return place(hue); }\n}')
        report = query(source, file="a.js")
        self.assertTrue(report["complete"], report)
        self.assertEqual([t["site"]["line"] for t in terminals(report)], [4])
        maybe = query('def place(caption): return caption\n'
                      'def draw(flag):\n if flag:\n  shade="sky"\n return place(shade)')
        self.assertFalse(maybe["complete"])
        self.assertCountEqual(kinds(maybe), ["unknown", "literal"])

    def test_exact_java_overload_and_unknown_write(self):
        result = query('class Canvas { static int mark(int caption){return caption;}'
                       'static boolean mark(boolean flag){return flag;}'
                       'static boolean show(){return mark(true);}'
                       'static int draw(){return mark(7);} }', file="Canvas.java")
        self.assertTrue(result["complete"], result)
        self.assertEqual([t["literalKind"] for t in terminals(result)], ["integer"])
        for body in ("shade += 2; return mark(shade);", "return mark(shade++);"):
            bad = query("class Canvas {static int mark(int caption){return caption;}"
                        "static int paint(){int shade=7; " + body + "}}", file="Canvas.java")
            self.assertFalse(bad["complete"])
            self.assertNotIn("literal", kinds(bad))

    def test_call_cycle_and_local_cycle_do_not_hide_an_independent_source(self):
        recursive = query('def tile(caption): return tile(caption)\ndef draw(): return tile("a")')
        self.assertFalse(recursive["complete"])
        self.assertCountEqual(kinds(recursive), ["cycle", "literal"])
        local = query('def tile(caption): return caption\ndef draw(flag):\n s="x"\n'
                      ' while flag:\n  s=s\n return tile(s)')
        self.assertFalse(local["complete"])
        self.assertIn("cycle", kinds(local))
        self.assertIn("literal", kinds(local))

    def test_nested_bindings_and_expansion_cannot_supply_ordinary_edges(self):
        for body in ("def draw(place): return place(1)", "def draw(): return place(caption=42)",
                     "def draw(xs): return place(*xs)"):
            unknown = query("def place(caption): return caption\n" + body)
            self.assertFalse(unknown["complete"])
            self.assertEqual(kinds(unknown), ["open-parameter"])
            self.assertEqual(unknown["unresolvedSites"], 1)
        unsupported = query("def draw(caption=None): return caption")
        self.assertFalse(unsupported["complete"])
        self.assertNotIn("literal", kinds(unsupported))

    def test_selection_and_cache_cannot_cross_snapshots(self):
        files = {"a.py": "def title(caption): return caption",
                 "b.py": "from a import title\ndef draw(): return title(42)"}
        v, engine = fixture(files)
        key = selected(v, "a.py", b"caption")
        result = engine.describe(*key)
        self.assertTrue(result["complete"], result)
        result["paths"][0]["steps"][0]["argument"]["byteOffset"].clear()
        result["paths"].clear()
        with patch("jstring.argument_sources._Query.run", side_effect=AssertionError("cache miss")):
            second = engine.describe(*key)
            self.assertIn("start", second["paths"][0]["steps"][0]["argument"]["byteOffset"])
        changed = v.updated(dict(files, **{"b.py": "from a import title\ndef draw(hue): return title(hue)"}))
        _, fresh = fixture({}, view=changed)
        new_key = selected(changed, "a.py", b"caption")
        self.assertEqual(kinds(fresh.describe(*new_key)), ["open-parameter"])
        self.assertFalse(fresh.describe(*key)["complete"])
        self.assertTrue(engine.describe(*key)["complete"])
        self.assertFalse(engine.describe(*selected(v, "b.py", b"42"))["complete"])
        self.assertIsNone(v._dataflow)

    def test_review_remaps_each_external_position_and_not_a_changed_copy(self):
        from jstring.review import _Maps

        def inspect(files):
            view, engine = fixture(files)
            return engine.describe(*selected(view, "panel.py", b"caption"))

        files = {"panel.py": b"def place(caption): return caption\n",
                 "page.py": b'from panel import place\ndef draw():\n shade="sky"\n return place(shade)\n'}
        original = inspect(files)
        self.assertTrue(original["complete"])
        moved = {file: b"# header\n" + source for file, source in files.items()}
        self.assertTrue(_Maps(files, moved).equivalent_fact(original, inspect(moved)))
        edited = dict(files, **{"page.py": files["page.py"].replace(b"sky", b"sea")})
        # Equal shape, byte length and literal category. Only the definition
        # line in the other file can distinguish these reports.
        after = inspect(edited)
        self.assertEqual(original, after)
        self.assertFalse(_Maps(files, edited).equivalent_fact(original, after))

    def test_work_and_output_limits_hold_on_warm_and_cold_queries(self):
        for key in ("max_depth", "max_functions", "max_sites", "max_paths", "max_work"):
            with self.subTest(key=key):
                v, engine = fixture({"a.py": TWO}, **{key: 0})
                selected_node = selected(v, "a.py", b"caption")
                report = engine.describe(*selected_node)
                self.assertFalse(report["complete"])
                self.assertTrue(report["truncated"], report)
                self.assertTrue(report["reasons"])
                self.assertEqual(report, engine.describe(*selected_node))
                with self.assertRaises(ValueError):
                    ArgumentSources(engine.callers, **{key: True})
                with self.assertRaises(ValueError):
                    ArgumentSources(engine.callers, **{key: -1})
        for limits in (dict(max_paths=1), dict(max_sites=4), dict(max_functions=2)):
            report = query(TWO, **limits)
            self.assertTrue(report["truncated"])
            self.assertFalse(report["complete"])
            self.assertEqual(kinds(report), ["literal"])
            self.assertTrue(report["paths"][0]["complete"])
        self.assertTrue(query(TWO, index={"max_calls": 0})["truncated"])

    def test_result_cache_has_an_aggregate_cap(self):
        source = "".join(f'def layer{i}():\n s="x"\n return s\n' for i in range(70))
        v, engine = fixture({"a.py": source})
        for line in range(70):
            base = source.index("return s", source.index(f"def layer{line}("))
            node = v.evaluator.exact_node("a.py", base + 7, base + 8)
            self.assertTrue(engine.describe("a.py", node, v._unit(enclosing(node), "python"))["complete"])
        self.assertLessEqual(len(engine._cache), 64)
        self.assertLessEqual(engine._weight, 4096)

    def test_shared_prefix_counts_twice_and_deep_routes_are_explicit(self):
        src = 'def place(caption): return caption\ndef draw(): return place("sky"+"cloud")'
        # Each leaf has a literal site, three edge locations and one concat.
        prefix = query(src, max_sites=9)
        self.assertTrue(prefix["truncated"])
        self.assertEqual(kinds(prefix), ["literal"])
        full = query(src, max_sites=10)
        self.assertEqual(prefix["paths"], full["paths"][:1])
        self.assertTrue(full["complete"])
        chain = ("def f0(caption): return caption\n" +
                 "".join(f"def f{i}(tone): return f{i-1}(tone)\n" for i in range(1, 7)) +
                 'def draw(): return f6("sky")')
        too_deep = query(chain)
        self.assertFalse(too_deep["complete"])
        self.assertTrue(too_deep["truncated"])
        self.assertFalse(too_deep["paths"])

    def test_syntax_only_boundaries(self):
        text = ('def place(caption): return caption\ndef draw(): return place("cloud")\n'
                'place("sky")')
        result = query(text)
        self.assertFalse(result["complete"])
        self.assertEqual(kinds(result), ["literal", "unknown"])
        self.assertEqual(kinds(query("def place(caption): return caption")), ["open-parameter"])
        guard = query("def place(caption): return caption\ndef draw(n): return place(n[0])")
        self.assertEqual(kinds(guard), ["unknown"])
        unsupported = query("package ui\nfunc draw(caption string) string {return caption}", file="ui.go")
        self.assertFalse(unsupported["complete"])
        self.assertFalse(unsupported["paths"])

    def test_no_attribution_through_early_reads_nested_writes_or_interpolation(self):
        python = "def place(caption): return caption\n"
        js = "function place(caption){return caption;}\n"
        for file, source in (
            ("a.py", python + 'def draw():\n old=place(hue)\n hue="blue"\n return old'),
            ("a.py", python + 'def draw(hue): return place(f"tile{hue}")'),
            ("a.js", js + 'function draw(){let hue="old"; { const t=place(hue); let hue="new"; return t; }}'),
            ("a.js", js + 'function draw(){return place?.("sky");}'),
            ("a.js", js + 'function draw(){return place(...["sky"]);}'),
            ("a.js", 'function place(gap,caption){return caption;}'
             'function draw(){let hue="old"; return place(hue="new",hue);}'),
        ):
            with self.subTest(file=file, source=source):
                result = query(source, file=file)
                self.assertFalse(result["complete"])
                self.assertNotIn("literal", kinds(result))

    def test_oracle_checks_multiplicity_roles_and_pressure_separately(self):
        panel = cases()
        self.assertEqual(len(panel), 114)
        self.assertEqual(len({item["id"] for item in panel}), len(panel))
        self.assertEqual(digest(panel), digest(cases()))
        item = next(row for row in panel if row["id"] == "js/diamond")
        paths = [dict(p, reasons=[]) for p in item["expected"]]
        answer = dict(paths=paths, complete=True, reasons=[], truncated=False)
        self.assertTrue(score(item, answer)["passCase"])
        answer["paths"][-1] = answer["paths"][0]
        points = score(item, answer)
        self.assertEqual((points["hit"], points["missing"], points["extra"]), (3, 1, 1))
        pressure = next(row for row in panel if row["id"] == "py/pressure")
        prefix = dict(complete=False, reasons=["budget"], truncated=True,
                      paths=[dict(pressure["expected"][0], reasons=[])])
        points = score(pressure, prefix)
        self.assertTrue(points["passCase"])
        self.assertEqual(points["missing"], 32)
        prefix["truncated"] = False
        self.assertFalse(score(pressure, prefix)["passCase"])
