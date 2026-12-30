"""Compare the text reaching the same drawing site under positional inputs."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from jstring.review import review
from jstring.review_context import context_json
from tests.test_review_contract import record


OPTIONS = dict(captures="X", facts="argument_sources",
               contract={"boundary": "function", "choices": "composed-text"})
BUCKETS = ("same", "changed", "added", "removed", "excluded")


def drawing(expression, params="light", skip=None):
    guard = f"    if {skip}: return 'blank'\n" if skip else ""
    return f"def draw({params}):\n{guard}    tone = {expression}\n    return tone\n"


def compare(old, new, rules=("paint",), **options):
    def rows(source):
        return [record("a.py", source, "tone", rule) for rule in rules]

    kwargs = dict(OPTIONS, before_records=rows(old), align_text_parameters=True)
    kwargs.update(options)
    return review({"a.py": old.encode()}, {"a.py": new.encode()}, rows(new), **kwargs)


class TextDelta(unittest.TestCase):
    def solved(self, old, new, inputs, **rows):
        report = compare(old, new)
        self.assertEqual(report["textAlignment"], "position")
        item, = report["items"]
        expected = {key: rows.get(key, []) for key in BUCKETS}
        changed = any(expected[key] for key in ("changed", "added", "removed"))
        self.assertEqual(item["textDelta"], dict(
            complete=True, status="solved", comparison="changed" if changed else "equal",
            inputs=inputs, **expected))
        return item

    def unknown(self, item):
        delta = item["textDelta"]
        self.assertIs(delta["complete"], False)
        self.assertEqual(delta["comparison"], "unknown")
        self.assertTrue(delta["reasons"])
        self.assertTrue(set(BUCKETS).isdisjoint(delta))

    def test_constant_replacement(self):
        self.solved(drawing("'copper'"), drawing("'silver'"), 2, changed=[0, 1])

    def test_identical_partitions_can_swap_every_value(self):
        old = drawing("'ink' if light else 'chalk'")
        new = drawing("'chalk' if light else 'ink'")
        item = self.solved(old, new, 2, changed=[0, 1])
        for side in ("before", "after"):
            self.assertEqual(item[side]["facts"]["argument_sources"]["groups"], [[0], [1]])

    def test_concatenation_and_renaming_preserve_text(self):
        old = drawing("'sky' if light else 'sea'")
        new = drawing("'s' + ('ky' if bright else 'ea')", "bright")
        self.solved(old, new, 2, same=[0, 1])

    def test_reordered_names_follow_positions(self):
        old = drawing("'sky' if light else 'sea'", "light, bold")
        new = drawing("'sky' if light else 'sea'", "bold, light")
        self.solved(old, new, 4, same=[0, 3], changed=[1, 2])

    def test_first_parameter_is_least_significant(self):
        old = drawing("'sand'", "light, bold")
        new = drawing("'gold' if light else 'sand'", "light, bold")
        self.solved(old, new, 4, same=[0, 2], changed=[1, 3])

    def test_exits_change_reachability_in_both_directions(self):
        old = drawing("'sand'", "light, bold", "light")
        new = drawing("'sand'", "light, bold", "bold")
        self.solved(old, new, 4, same=[0], added=[1], removed=[2], excluded=[3])

    def test_unreachable_on_both_sides(self):
        old = drawing("'sand'", skip="light or not light")
        new = drawing("'gold'", skip="light or not light")
        self.solved(old, new, 2, excluded=[0, 1])

    def test_multiple_rules_own_independent_results(self):
        report = compare(drawing("'sky'"), drawing("'sea'"), rules=("fill", "stroke"))
        first, second = report["items"]
        self.assertEqual(first["textDelta"], second["textDelta"])
        first["textDelta"]["changed"].clear()
        self.assertEqual(second["textDelta"]["changed"], [0, 1])

    def test_unknown_text_on_either_side(self):
        known = drawing("'sky'")
        unknown = drawing("'sky' if light else light")
        for old, new in ((known, unknown), (unknown, known), (unknown, unknown)):
            with self.subTest(old=old, new=new):
                item, = compare(old, new)["items"]
                self.unknown(item)

    def test_different_arity_even_for_constant_text(self):
        item, = compare(drawing("'sky'"), drawing("'sky'", "light, bold"))["items"]
        self.unknown(item)

    def test_empty_explicit_baseline_is_paired(self):
        source = drawing("'sky'")
        item, = compare(source, source, before_records=[])["items"]
        self.unknown(item)

    def test_opt_in_preserves_pending_decisions(self):
        old = drawing("'sky' if light else 'sea'")
        for new in (old, drawing("'gold'")):
            with self.subTest(new=new):
                data = {"a.py": old.encode()}
                plain = review(data, {"a.py": new.encode()}, [record("a.py", new, "tone")],
                               before_records=[record("a.py", old, "tone")], **OPTIONS)
                self.assertNotIn("textAlignment", plain)
                self.assertNotIn("textDelta", plain["items"][0])
                self.assertEqual(compare(old, new, align_text_parameters=False), plain)
                aligned = compare(old, new, pending_only=True)
                item, = aligned["items"]
                self.assertTrue(item["needsReview"])
                self.assertEqual(item["status"], plain["items"][0]["status"])
                self.assertEqual(aligned["summary"], plain["summary"])

    def test_context_contains_counts_only(self):
        report = compare(drawing("'cobaltBlue'"), drawing("'ochreYellow' if light else 'cobaltBlue'"))
        page = context_json(report)
        for text in ("cobaltBlue", "ochreYellow"):
            self.assertNotIn(text, json.dumps(report))
            self.assertNotIn(text, str(page))
        item, = json.loads(page)["items"]
        self.assertEqual(item["textDelta"], dict(comparison="changed", inputs=2, same=1,
                                                changed=1, added=0, removed=0, excluded=0))

    def test_option_type_and_contract_validation(self):
        options = dict(OPTIONS, before_records=[], align_text_parameters=True)
        for value in (1, 0, None, "true"):
            with self.subTest(value=value), self.assertRaises(TypeError):
                review({}, {}, [], **dict(options, align_text_parameters=value))
        for change in (dict(before_records=None), dict(contract=None), dict(facts="value"),
                       dict(contract={"boundary": "function", "choices": "boolean-text"})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review({}, {}, [], **dict(options, **change))

    def test_cli_compares_committed_sources(self):
        repo = Path(self.enterContext(tempfile.TemporaryDirectory()))
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(PYTHONUTF8="1", PYTHONPATH=str(Path(__file__).resolve().parents[1]))

        def git(*args):
            subprocess.check_output([
                "git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false",
                "-c", "core.hooksPath=no-hooks", *args], cwd=repo, env=env)

        git("init", "--quiet")
        old, new = drawing("'sky'"), drawing("'sea' if light else 'sky'")
        for source in (old, new):
            (repo / "a.py").write_bytes(source.encode())
            git("add", "--", "a.py")
            git("commit", "-qm", "paint")
        (repo / "a.py").write_bytes(b"# working tree\n")
        (repo / "before.json").write_bytes(json.dumps([record("a.py", old, "tone")]).encode())
        result = subprocess.run([
            sys.executable, "-B", "-m", "jstring", "review", "--base", "HEAD~1",
            "--before", "before.json", "--capture", "X", "--facts", "argument_sources",
            "--contract", json.dumps(OPTIONS["contract"]), "--align-text-parameters", "--", "a.py"],
            cwd=repo, env=env, input=json.dumps([record("a.py", new, "tone")]).encode(),
            capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["textAlignment"], "position")
        item, = report["items"]
        self.assertEqual(item["textDelta"], compare(old, new)["items"][0]["textDelta"])
