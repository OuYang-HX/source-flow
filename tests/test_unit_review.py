"""PR comparisons of explicit UI sources without ast-grep records."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from jstring.cli import main
from jstring.git_snapshot import GitPair
from jstring.review import review


class UnitReviewTests(unittest.TestCase):
    def test_compare_local_statements_and_preserve_shifted_function(self):
        footer = b'\ndef footer():\n    caption("Help")\n'
        old = {"ui.py": b'def render(title):\n    caption(title)\n' + footer}
        new = {"ui.py": b'def render(title):\n    label = title\n    if title:\n        caption(label)\n' + footer}
        report = review(old, new)
        self.assertEqual((report["mode"], report["schemaVersion"]), ("units", 2))
        self.assertEqual(set(report["analyses"]), {"syntax", "symbols", "control", "flow", "calls"})
        changed, stable = report["items"]
        self.assertEqual(changed["status"], "changed")
        self.assertEqual(changed["after"]["scope"], ["render"])
        self.assertTrue({"symbols-changed", "control-changed", "flow-changed"} <= set(changed["reasons"]))
        left, right = (changed[key]["facts"] for key in ("before", "after"))
        self.assertEqual([left["control"]["complexity"], right["control"]["complexity"]], [1, 2])
        self.assertEqual([s["name"] for s in right["symbols"]["symbols"]], ["title", "label"])
        self.assertEqual(stable["status"], "unchanged")
        self.assertNotEqual(stable["before"]["line"], stable["after"]["line"])
        self.assertFalse(stable["needsReview"])

    def test_unchanged_caller_gets_new_evidence_for_one_of_two_candidate_definitions(self):
        old = {"ui.py": b'def render():\n    return title()\n',
               "labels.py": b'def title():\n    return "Home"\n',
               "other.py": b'def title():\n    return "Info"\n'}
        # Same spelling, location and byte length for the modified definition.
        new = {**old, "labels.py": old["labels.py"].replace(b"Home", b"More")}
        report = review(old, new)
        self.assertEqual(report["changedFiles"], ["labels.py"])
        items = {i["file"]: i for i in report["items"]}
        caller = items["ui.py"]
        self.assertEqual(caller["status"], "impacted")
        self.assertIn("calls-changed", caller["reasons"])
        calls = caller["after"]["facts"]["calls"]
        self.assertEqual(calls["basis"], "syntactic-name")
        self.assertCountEqual([c["file"] for c in calls["sites"][0]["candidates"]], ["labels.py", "other.py"])
        self.assertEqual(items["other.py"]["status"], "unchanged")

    def test_add_remove_and_empty_baseline(self):
        same = b'def render():\n    return "Home"\n'
        old = {"ui.py": same, "old.py": b'def old():\n    return "Old"\n'}
        new = {"ui.py": same + b'\ndef extra():\n    return "More"\n'}
        report = review(old, new, facts="syntax,control")
        self.assertEqual(report["summary"]["byStatus"], {"added": 1, "removed": 1, "unchanged": 1})
        for item in report["items"]:
            side = item.get("after", item.get("before"))
            self.assertEqual(set(side["facts"]), {"syntax", "control"})
        self.assertEqual(review(None, new)["summary"]["byStatus"], {"added": 2})

    def test_file_item_keeps_module_edits_visible(self):
        body = b'\ndef render():\n    caption(TITLE)\n'
        for a, b in [(b'TITLE = "Home"', b'TITLE = "Help"'),
                     (b'from english import TITLE', b'from french import TITLE')]:
            old, new = {"ui.py": a + body}, {"ui.py": b + body}
            report = review(old, new)
            items = {i["ruleId"]: i for i in report["items"]}
            self.assertEqual(items["function"]["status"], "unchanged")
            self.assertTrue(items["file"]["needsReview"])
            self.assertEqual(items["file"]["after"]["facts"]["syntax"]["kind"], "module")
            with self.assertRaisesRegex(ValueError, "unit record limit"):
                review(old, new, max_records=3)  # Two bodies plus two module records.

    def test_stable_last_function_with_repeated_closing_line(self):
        for path, data in [
            ("ui.js", b'function edit() {\n    caption("Home");\n}\n'
                      b'function same() {\n    caption("Help");\n}\n'),
            ("ui.go", b'package ui\nfunc edit() {\n    caption("Home")\n}\n'
                      b'func same() {\n    caption("Help")\n}\n'),
            ("ui.py", b'def edit():\n    caption("Home")\n    return\n'
                      b'def same():\n    caption("Help")\n    return\n'),
        ]:
            with self.subTest(path=path):
                report = review({path: data}, {path: data.replace(b"Home", b"Welcome")})
                edited, stable = report["items"]
                self.assertTrue(edited["needsReview"])
                self.assertEqual(stable["after"]["scope"], ["same"])
                self.assertEqual(stable["status"], "unchanged")

    def test_overloads_are_not_paired_by_ordinal(self):
        code = (b'class View {\n  void show(int size) {caption("Home");}\n'
                b'  void show(String size) {caption("Help");}\n}\n')
        new = code.replace(b"Home", b"More").replace(b"Help", b"Info")
        report = review({"View.java": code}, {"View.java": new})
        self.assertEqual(report["summary"]["byStatus"], {"unpaired": 4})
        self.assertEqual(report["summary"]["needsReview"], 4)

    def test_parse_failure_cannot_establish_function_addition_or_removal(self):
        good = {"ui.py": b'def render():\n    caption("Home")\n'}
        bad = {"ui.py": b'def render(:\n    caption("Home")\n'}
        for before, after, side in [(good, bad, "after"), (bad, good, "before")]:
            with self.subTest(side=side):
                report = review(before, after)
                self.assertEqual(report["sourceErrors"][0]["side"], side)
                items = {i["ruleId"]: i for i in report["items"]}
                self.assertTrue(items["file"]["needsReview"])
                self.assertEqual(items["function"]["status"], "unpaired")
                self.assertIn("source-errors", items["function"]["reasons"])

    def test_input_and_unit_budgets(self):
        files = {"ui.py": b'def render():\n    caption("Home")\n'}
        with self.assertRaisesRegex(ValueError, "unit record limit"):
            review(files, files, max_records=1)
        self.assertEqual(review(files, files, max_records=2)["summary"]["needsReview"], 0)
        for options in ({"captures": "TITLE"}, {"before_records": []}, {"facts": "absent"}):
            with self.assertRaises(ValueError):
                review(files, files, **options)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            main(["review", "--units", "--after", "-", "ui.py"])
        self.assertEqual(error.exception.code, 2)

    def test_cli_pages_cover_every_changed_unit_once_without_reading_stdin(self):
        def views(title):
            data = "".join(f'def tab{i}():\n    return "{title}"\n' for i in range(7))
            return {"ui.py": data.encode() + b'def stable(): return "Help"\n'}

        pair = GitPair("1" * 40, "2" * 40, views("主页"), views("详情"))
        output = io.StringIO()
        with patch("jstring.git_snapshot.read_pair", return_value=pair), \
                patch("sys.stdin") as stdin, redirect_stdout(output):
            self.assertEqual(main(["review", "--units", "--base", "old", "--head", "new",
                                   "--format", "context-pages", "--context-bytes", "2200", "ui.py"]), 0)
            stdin.buffer.read.assert_not_called()
            stdin.read.assert_not_called()
        pages = output.getvalue().splitlines(keepends=True)
        self.assertGreater(len(pages), 1)
        names = []
        for raw in pages:
            self.assertLessEqual(len(raw.encode()), 2200)
            page = json.loads(raw)
            self.assertEqual((page["mode"], page["base"], page["head"]), ("units", pair.base_id, pair.head_id))
            self.assertEqual(page["offset"], len(names))
            self.assertEqual(page["summary"]["needsReview"], 7)
            names.extend(item["after"]["scope"][0] for item in page["items"])
            self.assertEqual(page["omitted"], 7 - len(names))
            self.assertNotIn("详情", json.dumps(page, ensure_ascii=False))
        self.assertEqual(names, [f"tab{i}" for i in range(7)])
