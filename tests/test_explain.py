"""Evidence is optional, bounded and local to the chosen use of a string."""
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from jstring import Evaluator
from jstring.cli import main
from jstring.proof import MAX_STEPS

ROOT = Path(__file__).resolve().parents[1]


def lookup(source, expr, file="menu.py", **other):
    start = source.encode().rindex(expr.encode())
    v = Evaluator({file: source, **other}, explain=True).at(
        file, start, start + len(expr.encode()), text=expr)
    return v, v.to_dict()["explanation"]["steps"]


class ExplainTests(unittest.TestCase):
    def test_explanation_is_optional_for_all_examples(self):
        suites = json.loads((ROOT / "evaluation/manifest.json").read_text(encoding="utf-8"))["suites"]
        count = 0
        for suite in suites:
            sources = {file: (ROOT / file).read_bytes() for file in suite["sources"]}
            plain = Evaluator(sources)
            traced = Evaluator(sources, explain=True)
            for label in suite["expected"]:
                file, offsets = label.rsplit("@", 1)
                start, end = map(int, offsets.split(":"))
                with self.subTest(label=label):
                    old = plain.at(file, start, end)
                    new = traced.at(file, start, end)
                    self.assertEqual(old, new)
                    self.assertEqual(hash(old), hash(new))
                    self.assertEqual(old.to_dict(), new.to_dict(explain=False))
                    self.assertEqual(set(old.to_dict()), {"kind", "values", "reason"})
                    info = new.to_dict()["explanation"]
                    self.assertFalse(info["truncated"])
                    self.assertTrue(info["steps"])
                    for step in info["steps"]:
                        self.assertNotIn("text", step)
                        if "file" not in step:
                            self.assertIn(step["op"], ["join", "concat"])
                            continue
                        data = sources[step["file"]]
                        span = step["byteOffset"]
                        self.assertTrue(data[span["start"]:span["end"]].decode())
                        self.assertEqual(data[:span["start"]].count(b"\n") + 1, step["line"])
                    count += 1
        self.assertEqual(count, 37)

    def test_query_generator_does_not_inherit_the_outer_explanation(self):
        outer = Evaluator({"ui.py": 'caption("day")'}, explain=True)
        inner = Evaluator({"other.py": 'title = "sun"'})

        def queries():
            other = inner.at("other.py", 8, 13)
            self.assertEqual(other.values, ("sun",))
            self.assertNotIn("explanation", other.to_dict())
            yield (8, 13, '"day"')

        result, = outer.at_many("ui.py", queries())
        self.assertEqual(result.values, ("day",))
        self.assertEqual(result.to_dict()["explanation"]["steps"][0]["file"], "ui.py")

    def test_overwrite_and_excluded_branch(self):
        source = '''class Page {
          void draw() {
            String title = "earlier";
            title = "New";
            if (false) title = "unused";
            caption(title);
          }
        }'''
        value, steps = lookup(source, "title", "Page.java")
        self.assertEqual(value.values, ("New",))
        self.assertEqual([s["op"] for s in steps], ["literal", "assign", "read"])
        self.assertEqual([s["line"] for s in steps], [4, 4, 6])
        self.assertNotIn("earlier", json.dumps(value.to_dict()))

    def test_same_string_in_two_branches_retains_both_assignments(self):
        source = '''let title;
          if (compact) title = "Hi";
          else title = "Hi";
          caption(title);'''
        value, steps = lookup(source, "title", "tab.js")
        self.assertEqual(value.values, ("Hi",))
        self.assertEqual([s["line"] for s in steps if s["op"] == "assign"], [2, 3])
        self.assertIn("join", [s["op"] for s in steps])

    def test_cross_file_position_and_sql_projected_columns(self):
        helper = 'TITLE="Today"\ndef frame(t): return "[" + t + "]"'
        v, steps = lookup("import labels\ncaption(labels.frame(labels.TITLE))", "labels.frame(labels.TITLE)",
                          **{"labels.py": helper})
        self.assertEqual(v.values, ("[Today]",))
        self.assertIn(("field", "labels.py", 1), [(s["op"], s.get("file"), s.get("line")) for s in steps])
        self.assertIn(("return", "labels.py", 2), [(s["op"], s.get("file"), s.get("line")) for s in steps])
        self.assertEqual(steps[-1]["file"], "menu.py")
        v, steps = lookup("WITH tabs AS (SELECT 'A' AS t\nUNION ALL SELECT 'B')\nSELECT t FROM TABS;",
                          "t", "tabs.sql")
        self.assertEqual(set(v.values), {"A", "B"})
        self.assertEqual([s["line"] for s in steps if s["op"] == "column"], [1, 2])

    def test_incomplete_join_reports_input_categories_without_publishing_a_value(self):
        for then, other, kinds in [
            ('"Home"', 'name', ['constant', 'unknown']),
            ('name', 'compact ? "Home" : "Calendar"', ['unknown', 'finite']),
            ('name', 'other', ['unknown', 'unknown']),
        ]:
            with self.subTest(kinds=kinds):
                src = ('class Panel { String title(boolean compact, boolean dark, String name, String other) {'
                       f'String t; if (dark) t = {then}; else t = {other}; return t;'
                       '}}')
                result, steps = lookup(src, "t", "Panel.java")
                self.assertEqual((result.kind, result.values), ("unknown", ()))
                self.assertEqual([s["inputKinds"] for s in steps if "inputKinds" in s], [kinds])
                self.assertNotIn("Home", json.dumps(result.to_dict()))

    def test_same_arguments_different_origins_do_not_share_explanations(self):
        for path, source in [
            ("a.java", 'class Page { static String tag(String t){return t;} void go(){\n'
                       'caption(tag("🌿"));\ncaption(tag("🌿"));\n}}'),
            ("a.js", 'function tag(t){return t;}\ncaption(tag("🌿"));\ncaption(tag("🌿"));'),
            ("a.py", 'def tag(t): return t\ncaption(tag("🌿"))\ncaption(tag("🌿"))'),
            ("a.go", 'package ui\nfunc tag(t string) string { return t }\nfunc draw(){\n'
                     'caption(tag("🌿"))\ncaption(tag("🌿"))\n}'),
        ]:
            with self.subTest(path=path):
                data = source.encode()
                expr = 'tag("🌿")'.encode()
                e = Evaluator({path: data}, explain=True)
                positions = [data.index(expr), data.rindex(expr)]
                for start in positions + positions[::-1]:
                    v = e.at(path, start, start + len(expr))
                    self.assertEqual(v.values, ("🌿",))
                    steps = v.to_dict()["explanation"]["steps"]
                    literals = [s["byteOffset"]["start"] for s in steps if s["op"] == "literal"]
                    self.assertEqual(literals, [start + 4])

    def test_unknown_cycle_truncation_and_invalid_range(self):
        v, steps = lookup("def label(t): return label(t)\ncaption(label('a'))", "label('a')")
        self.assertEqual(v.kind, "unknown")
        self.assertIn("cyclic", v.reason)
        self.assertTrue(steps)
        source = 't="start"\n' + ('t += "!"\n' * 100) + 'caption(t)'
        value, steps = lookup(source, "t")
        self.assertEqual(value.values, ("start" + "!" * 100,))
        self.assertEqual(len(steps), MAX_STEPS)
        self.assertTrue(value.to_dict()["explanation"]["truncated"])
        self.assertEqual(steps[-1]["line"], 102)
        e = Evaluator({"ui.py": source}, explain=True)
        self.assertEqual(e.at("ui.py", -1, 0).to_dict()["explanation"], {"steps": [], "truncated": False})

    def test_cli_modes_preserve_raw_record(self):
        folder = ROOT / "examples/linked/py"
        args = ["at", str(folder / "panel.py"), "--with-source", str(folder / "labels.py"),
                "--line", "5", "--column", "15"]
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(args + ["--explain"]), 0)
        one = json.loads(stdout.getvalue())
        self.assertEqual(one["values"], ["【今日简报】"])
        self.assertNotIn(str(ROOT), stdout.getvalue())
        original = {"file": "missing.py", "note": "keep this row"}
        stdout = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(original))), redirect_stdout(stdout):
            self.assertEqual(main(["annotate", "--explain", "--capture", "TITLE", str(folder / "panel.py")]), 0)
        row = json.loads(stdout.getvalue())
        self.assertEqual(row.pop("stringValue")["explanation"]["steps"], [])
        self.assertEqual(row, original)

    def test_lookup_positions_keep_the_key_separate(self):
        for file, src in [
            ("hello.py", 'def title():\n    key = "home"\n    labels = {"home": "首页"}\n    return labels[key]'),
            ("hello.js", 'const key = "home";\nconst labels = Object.freeze({home:"首页"});\ncaption(labels[key]);'),
        ]:
            with self.subTest(file=file):
                ev = Evaluator({file: src}, explain=True)
                lines = src.splitlines()
                for token in ("labels", "[", "key"):
                    val = ev.at_position(file, len(lines), lines[-1].index(token) + 1)
                    self.assertEqual(val.values, ("home",) if token == "key" else ("首页",))
                    if token != "key":
                        self.assertIn("lookup", [s["op"] for s in val.to_dict()["explanation"]["steps"]])
