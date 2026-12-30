"""Public snapshot and review behavior on an art class example."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from jstring import Evaluator, Inspector
from jstring.cli import main
from jstring.git_snapshot import GitPair
from jstring.review import review


# Keep a small edit local within a realistically sized source file.
NOTES = "/* " + "绘画课 " * 120 + " */\r"
BRUSH = "Brush.java"
BOARD = "Board.java"
CALL = "Brush.color()"
LESSON = {
    BRUSH: (NOTES + 'class Brush {\rstatic String color(){return "红";}\r}').encode(),
    BOARD: b'class Board { String paint(){return Brush.color();} }',
}


def change(expr):
    return {**LESSON, BRUSH: LESSON[BRUSH].replace('"红"'.encode(), expr.encode())}


def color(view):
    start = LESSON[BOARD].index(CALL.encode())
    return view.at(BOARD, start, start + len(CALL), facts="value,syntax")


class SyntaxUpdates(unittest.TestCase):
    def test_default_and_unchanged_updates(self):
        new = change('"紫"')
        plain = Evaluator(LESSON)
        for snapshot in (plain, plain.updated(new)):
            self.assertFalse(snapshot.incremental_syntax)
            self.assertIsNone(snapshot._trees)
            self.assertEqual(snapshot.incremental_files, 0)
        self.assertEqual(color(Inspector(LESSON).updated(new)), color(Inspector(new)))
        base = Evaluator(LESSON, incremental_syntax=True)
        same = base.updated(LESSON)
        self.assertIs(same.root_of(BRUSH), base.root_of(BRUSH))
        self.assertEqual(same.incremental_files, 0)

    def test_small_and_widespread_edits_fall_back(self):
        for old, new in [(LESSON[BOARD], LESSON[BOARD].replace(b"paint", b"draw")),
                         (LESSON[BRUSH], LESSON[BRUSH].replace("绘画课".encode(), "水彩课".encode()))]:
            base = Evaluator({BRUSH: old}, incremental_syntax=True)
            head = base.updated({BRUSH: new})
            self.assertEqual(head.incremental_files, 0)
            self.assertEqual(head.root_of(BRUSH).text, Evaluator({BRUSH: new}).root_of(BRUSH).text)

    def test_unchanged_call_tracks_each_branch(self):
        original = Inspector(LESSON, incremental_syntax=True)
        first = color(original)
        root = original.evaluator.root_of(BRUSH)
        old_text = root.text
        versions = [(original, LESSON, "红")]
        for expr, expected in [('"蓝" +\r "色"', "蓝色"), ('"绿"', "绿")]:
            sources = change(expr)
            branch = original.updated(sources)
            self.assertEqual(branch.evaluator.incremental_files, 1)
            self.assertIs(branch.evaluator.root_of(BOARD), original.evaluator.root_of(BOARD))
            versions.append((branch, sources, expected))
        for view, sources, expected in versions:
            answer = color(view)
            self.assertEqual(answer, color(Inspector(sources)))
            self.assertEqual(answer["facts"]["value"]["value"], expected)
            start = sources[BRUSH].index(b'"')
            end = sources[BRUSH].index(b';', start)
            query = BRUSH, start, end
            self.assertEqual(view.at(*query), Inspector(sources).at(*query))
            self.assertTrue(view.evaluator.has_exact_node(*query))
        self.assertEqual(root.text, old_text)
        self.assertEqual(color(original), first)

    def test_invalid_snapshots_then_recovery(self):
        base = Evaluator(LESSON, incremental_syntax=True)
        for bad in (change('"红" +'), change(r'"\u7ea2"'), {BRUSH: b'\xff'}):
            error = Evaluator(bad).source_error(BRUSH)
            with self.subTest(error=error):
                failed = base.updated(bad)
                self.assertTrue(failed.source_error(BRUSH))
                self.assertEqual(failed.source_error(BRUSH), error)
                self.assertIsNone(failed.root_of(BRUSH))
                self.assertEqual(failed.incremental_files, 0)
                restored = failed.updated(LESSON)
                self.assertEqual(restored.incremental_files, 0)
                self.assertEqual(restored.root_of(BRUSH).text, base.root_of(BRUSH).text)
                self.assertEqual(restored.updated(change('"黄"')).incremental_files, 1)

    def test_header_switch_requires_fresh_grammar(self):
        header = "brush.h"
        old = {header: NOTES + "int brush;"}
        base = Evaluator(old, languages={header: "c"}, incremental_syntax=True)
        self.assertEqual(base.language_of(header), "c")
        for new in (old, {header: NOTES + "namespace Art { int brush; }"}):
            head = base.updated(new, languages={header: "cpp"})
            self.assertEqual(head.language_of(header), "cpp")
            self.assertIsNotNone(head.root_of(header))
            self.assertIsNot(head.root_of(header), base.root_of(header))
            self.assertEqual(head.incremental_files, 0)

    def test_review_and_cli_counts_stay_outside_report(self):
        new = change('"青"')
        plain, stats = {}, {}
        report = review(LESSON, new, stats=plain)
        self.assertNotIn("incrementalFiles", plain)
        self.assertEqual(review(LESSON, new, incremental_syntax=True, stats=stats), report)
        self.assertEqual(stats, {**plain, "incrementalFiles": 1})
        pair = GitPair("1" * 40, "2" * 40, LESSON, new)
        output, errors = io.StringIO(), io.StringIO()
        with patch("jstring.git_snapshot.read_pair", return_value=pair) as read, \
                redirect_stdout(output), redirect_stderr(errors):
            self.assertEqual(main(["review", "--units", "--base", "old", "--head", "new",
                                   "--incremental-syntax", "--stats", BRUSH, BOARD]), 0)
        read.assert_called_once()
        self.assertEqual(json.loads(errors.getvalue()), stats)
        self.assertEqual(json.loads(output.getvalue()), dict(report, base=pair.base_id, head=pair.head_id))

    def test_reject_unknown_and_conflicting_policies(self):
        for policy in (1, "auto"):
            for constructor, args in [(Evaluator, (LESSON,)), (Inspector, (LESSON,)),
                                      (review, (LESSON, LESSON))]:
                with self.subTest(policy=policy, constructor=constructor):
                    with self.assertRaisesRegex(ValueError, "incremental_syntax"):
                        constructor(*args, incremental_syntax=policy)
        base = Evaluator(LESSON, incremental_syntax=True)
        self.assertIs(Inspector(base).evaluator, base)
        with self.assertRaisesRegex(ValueError, "incremental_syntax"):
            Inspector(base, incremental_syntax=False)
