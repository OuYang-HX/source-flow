"""Cross-file UI changes, bounded review handoff and opt-in CLI analyses."""
import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from jstring.cli import main
from jstring.git_snapshot import GitPair
from jstring.review import review
from jstring.review_context import context_pages


NUMERIC = {
    "view.py": b"from dims import scale\ndef draw():\n    width = scale(234567)\n    return width\n",
    "dims.py": b"def scale(n):\n    return n * 2\n",
}
OBJECTS = {
    "view.py": b"from dims import resize\ndef draw():\n    row = {}\n    copy = resize(row)\n    return copy\n",
    "dims.py": b'def resize(box):\n    box["internalPanelMetric"] = 8675309\n    return box\n',
}
FACTS = "aliases,interproc"


def replace_helper(files, old, new):
    return {**files, "dims.py": files["dims.py"].replace(old, new)}


def caller(report):
    item, = [item for item in report["items"] if item["file"] == "view.py" and item["ruleId"] == "function"]
    return item


def selected(path):
    text = "scale(234567)"
    start = NUMERIC["view.py"].index(text.encode())
    span = {"text": text, "range": {"byteOffset": {"start": start, "end": start + len(text)}}}
    return dict(span, file=path, ruleId="panel", metaVariables={"single": {"WIDTH": span}})


class InterproceduralReviewTests(unittest.TestCase):
    def test_unchanged_caller_depends_on_the_actual_definition(self):
        for fact, sources, old, new in [
            ("interproc", NUMERIC, b"n * 2", b"n * 3"),
            ("aliases", OBJECTS, b"return box", b"return {}"),
        ]:
            with self.subTest(fact=fact):
                report = review(sources, replace_helper(sources, old, new), facts=fact, include_values=True)
                self.assertEqual(report["changedFiles"], ["dims.py"])
                item = caller(report)
                self.assertEqual(item["status"], "impacted")
                self.assertTrue(item["needsReview"])
                self.assertIn(fact + "-changed", item["reasons"])
                before, after = (item[key]["facts"][fact] for key in ("before", "after"))
                for data in (before, after):
                    self.assertTrue(data["complete"], data)
                    self.assertEqual(data["calls"][0]["file"], "dims.py")
                if fact == "interproc":
                    self.assertEqual((before["value"], after["value"]), ([469134], [703701]))
                else:
                    self.assertEqual(before["pairs"], [{"left": 0, "right": 1, "relation": "must"}])
                    self.assertEqual(after["pairs"], [])

    def test_same_result_and_same_byte_offsets_still_require_review(self):
        for fact, sources, old, new in [
            ("interproc", NUMERIC, b"n * 2", b"n + n"),
            ("aliases", OBJECTS, b"8675309", b"8675308"),
        ]:
            with self.subTest(fact=fact):
                report = review(sources, replace_helper(sources, old, new), facts=fact, include_values=True)
                item = caller(report)
                self.assertEqual(item["before"]["facts"], item["after"]["facts"])
                self.assertEqual(item["status"], "impacted")
                self.assertIn(fact + "-changed", item["reasons"])

    def test_transitive_target_changes_but_unrelated_names_do_not(self):
        for fact, sources, function, old, new in [
            ("interproc", NUMERIC, b"scale", b"n * 2", b"n + n"),
            ("aliases", OBJECTS, b"resize", b"8675309", b"8675308"),
        ]:
            with self.subTest(fact=fact):
                helper = sources["dims.py"].replace(function, b"measure")
                delegate = b"from metrics import measure\ndef " + function + b"(arg):\n    return measure(arg)\n"
                base = {**sources, "dims.py": delegate, "metrics.py": helper, "other.py": helper}
                changed = helper.replace(old, new)
                irrelevant = caller(review(base, {**base, "other.py": changed}, facts=fact))
                self.assertEqual(irrelevant["status"], "unchanged")
                affected = caller(review(base, {**base, "metrics.py": changed}, facts=fact))
                self.assertEqual(affected["status"], "impacted")
                calls = affected["after"]["facts"][fact]["calls"]
                self.assertEqual([call["file"] for call in calls], ["dims.py", "metrics.py"])

    def test_line_shifts_in_caller_and_callee_do_not_change_the_fact(self):
        for fact, sources in [("aliases", OBJECTS), ("interproc", NUMERIC)]:
            with self.subTest(fact=fact):
                shifted = {path: b"\n\n" + data for path, data in sources.items()}
                item = caller(review(sources, shifted, facts=fact))
                self.assertEqual(item["status"], "unchanged")
                self.assertFalse(item["needsReview"])
                for side, delta in [("before", 0), ("after", 2)]:
                    self.assertEqual(item[side]["line"], 2 + delta)
                    call, = item[side]["facts"][fact]["calls"]
                    self.assertEqual((call["file"], call["line"]), ("dims.py", 1 + delta))
                    if fact == "interproc":
                        self.assertEqual(call["site"]["line"], 3 + delta)

    def test_unknown_on_either_side_remains_in_review_and_context(self):
        for fact, known, old, new in [
            ("interproc", NUMERIC, b"n * 2", b"customScale(n)"),
            ("aliases", OBJECTS, b"return box", b"return customLayout(box)"),
        ]:
            unknown = replace_helper(known, old, new)
            for before, after, missing in [
                (unknown, known, ("before",)),
                (known, unknown, ("after",)),
                (unknown, unknown, ("before", "after")),
            ]:
                with self.subTest(fact=fact, missing=missing):
                    report = review(before, after, facts=fact, include_values=True)
                    item = caller(report)
                    self.assertEqual(item["status"], "unresolved")
                    self.assertTrue(item["needsReview"])
                    brief = caller(json.loads(next(context_pages(report))))
                    for side in missing:
                        reason = f"{side}-{fact}-incomplete"
                        for row in (item, brief):
                            self.assertIn(reason, row["reasons"])
                            data = row[side]["facts"][fact]
                            self.assertFalse(data["complete"])
                            self.assertTrue(data["reasons"])
                            self.assertNotIn("value", data)

    def test_default_report_redacts_values_even_at_selected_calls(self):
        head = replace_helper(NUMERIC, b"n * 2", b"n * 3")
        for records, kwargs, expected in [
            (None, {}, [703701]),
            ([selected("view.py")], {"captures": "WIDTH"}, 703701),
        ]:
            with self.subTest(selected=bool(records)):
                public = review(NUMERIC, head, records, facts=FACTS, **kwargs)
                full = review(NUMERIC, head, records, facts=FACTS, include_values=True, **kwargs)
                self.assertEqual(full["summary"], public["summary"])
                row, = [item for item in full["items"] if item["file"] == "view.py"]
                self.assertEqual(row["after"]["facts"]["interproc"]["value"], expected)
                self.assertEqual(row["status"], "impacted")
                for data in (json.dumps(public).encode(), b"".join(context_pages(full))):
                    for token in (b"234567", b"469134", b"703701", b'"value"'):
                        self.assertNotIn(token, data)

    def test_compact_effects_and_evidence_do_not_expose_field_keys(self):
        head = replace_helper(OBJECTS, b"8675309", b"8675308")
        for include in (False, True):
            report = review(OBJECTS, head, facts="aliases", include_values=include)
            context = next(context_pages(report))
            for raw in [json.dumps(report).encode(), context]:
                for token in (b"internalPanelMetric", b"8675309", b"8675308"):
                    self.assertNotIn(token, raw)
            brief = caller(json.loads(context))["after"]["facts"]["aliases"]
            self.assertEqual((brief["variables"], brief["mustAlias"], brief["mayAlias"]), (2, 1, 0))
            self.assertEqual((brief["callCount"], brief["mutations"]), (1, 1))
            self.assertEqual(brief["evidence"], [["dims.py", 1]])
            self.assertTrue(brief["effects"]["returnsFresh"])
            self.assertFalse(set(brief) & {"calls", "objects", "pairs", "sites", "value"})
            helper, = [item for item in json.loads(context)["items"] if item["file"] == "dims.py"]
            effects = helper["after"]["facts"]["aliases"]["effects"]
            self.assertEqual((effects["writes"], effects["returns"]), ([0], [0]))

    def test_many_call_sites_keep_counts_and_bounded_evidence(self):
        names = [f"scale{i}" for i in range(6)]
        imports = ", ".join(names)
        sites = " + ".join(f"{name}(234567)" for name in names)
        base = {"view.py": f"from dims import {imports}\ndef draw(): return {sites}\n".encode(),
                "dims.py": "".join(f"def {name}(n): return n * 2\n" for name in names).encode()}
        head = replace_helper(base, b"n * 2", b"n * 3")
        full = review(base, head, facts="interproc", include_values=True)
        fact = caller(full)["after"]["facts"]["interproc"]
        self.assertEqual(fact["value"], [703701] * 6)
        compact = caller(json.loads(next(context_pages(full))))["after"]["facts"]["interproc"]
        self.assertEqual((compact["callSites"], compact["callCount"]), (6, 6))
        self.assertEqual(compact["evidence"], [["dims.py", line] for line in range(1, 5)])
        self.assertFalse(set(compact) & {"sites", "calls", "value"})


class InterproceduralCliTests(unittest.TestCase):
    def test_inspect_and_annotate_relocate_nested_evidence(self):
        folder = Path.cwd().parent / "layout-fixture"
        files = {folder / path: data for path, data in NUMERIC.items()}
        view, dims = map(str, files)
        row = selected(view)
        for args, expected, point in [
            (["inspect", view, "--with-source", dims, "--line", "3", "--column", "14",
              "--unit", "--facts", FACTS], [469134], "exit"),
            (["annotate", "--capture", "WIDTH", "--facts", FACTS, view, dims], 469134, "after-statement"),
        ]:
            with self.subTest(command=args[0]):
                out = io.StringIO()
                with patch.object(Path, "read_bytes", autospec=True, side_effect=files.__getitem__), \
                        patch("sys.stdin", io.StringIO(json.dumps([row]))), redirect_stdout(out):
                    self.assertEqual(main(args), 0)
                result = json.loads(out.getvalue())
                if args[0] == "annotate":
                    info = result.pop("analysis")
                    self.assertEqual(result, row)
                else:
                    info = result
                self.assertNotIn(str(folder), str(info))
                self.assertEqual(info["file"], "@1/view.py")
                facts = info["facts"]
                self.assertEqual(set(facts), {"interproc", "aliases"})
                for fact in facts.values():
                    self.assertTrue(fact["complete"], fact)
                    self.assertEqual(fact["calls"][0]["file"], "@2/dims.py")
                self.assertEqual(facts["interproc"]["calls"][0]["site"]["file"], "@1/view.py")
                self.assertEqual(facts["interproc"]["value"], expected)
                self.assertEqual(facts["aliases"]["point"], point)

    def test_review_units_cli_report_values_and_context(self):
        head = replace_helper(NUMERIC, b"n * 2", b"n * 3")
        pair = GitPair("1" * 40, "2" * 40, NUMERIC, head)
        for options in [[], ["--include-values"], ["--format", "context-pages"]]:
            with self.subTest(options=options):
                out = io.StringIO()
                with patch("jstring.git_snapshot.read_pair", return_value=pair) as read, \
                        patch("sys.stdin") as stdin, redirect_stdout(out):
                    self.assertEqual(main(["review", "--units", "--base", "old", "--head", "new",
                                           "--facts", FACTS, *options, "view.py", "dims.py"]), 0)
                read.assert_called_once()
                self.assertEqual(read.call_args.args[1:4], ("old", "new", ["view.py", "dims.py"]))
                stdin.read.assert_not_called()
                stdin.buffer.read.assert_not_called()
                report = json.loads(out.getvalue())
                self.assertEqual((report["mode"], report["base"], report["head"]),
                                 ("units", pair.base_id, pair.head_id))
                self.assertEqual(set(report["analyses"]), {"aliases", "interproc"})
                item = caller(report)
                self.assertEqual(item["status"], "impacted")
                self.assertTrue({"aliases-changed", "interproc-changed"} <= set(item["reasons"]))
                data = item["after"]["facts"]["interproc"]
                if "--include-values" in options:
                    self.assertEqual(data["value"], [703701])
                else:
                    self.assertNotIn("703701", out.getvalue())
                    self.assertNotIn("469134", out.getvalue())
                if "context-pages" in options:
                    self.assertEqual(data["evidence"], [["dims.py", 1]])
                    self.assertNotIn("calls", data)

    def test_default_paths_do_not_import_opt_in_modules(self):
        # A fresh interpreter makes this independent of unittest collection order.
        program = """
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from jstring import Inspector
from jstring.cli import main
from jstring.review import review
files = {"view.py": b"def draw(): return 2"}
facts = Inspector(files).at_position("view.py", 1, 5, unit=True)["facts"]
report = review(files, files)
out = io.StringIO()
with patch.object(Path, "read_bytes", return_value=files["view.py"]), redirect_stdout(out):
    main(["inspect", "view.py", "--line", "1", "--column", "5", "--unit"])
cli = json.loads(out.getvalue())["facts"]
modules = [name for name in sys.modules if name.startswith("jstring.")]
print(json.dumps([list(facts), report["analyses"], list(cli), modules]))
"""
        result = subprocess.run([sys.executable, "-B", "-c", program], cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, timeout=15, check=True)
        inspected, reviewed, cli, loaded = json.loads(result.stdout)
        self.assertEqual(inspected, cli)
        for names in (inspected, reviewed, cli):
            self.assertFalse({"aliases", "interproc", "parameters"} & set(names))
        self.assertFalse({"jstring.direct_calls", "jstring.call_values", "jstring.aliases",
                          "jstring.parameter_roles", "jstring.native_effects",
                          "jstring.alias_state", "jstring.alias_effects", "jstring.alias_transfer",
                          "jstring.native_alias", "jstring.object_syntax"} & set(loaded))
