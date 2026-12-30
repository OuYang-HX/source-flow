"""Independent public facts for overlapping classroom arithmetic selections."""
import unittest
from unittest.mock import patch

from jstring.review import review


def selections(source):
    start = source.rindex(b"total")
    capture = {"text": "total", "range": {"byteOffset": {"start": start, "end": start + 5}}}
    return [dict(capture, file="lesson.py", ruleId=rule, metaVariables={"single": {"X": capture}})
            for rule in ("sum", "difference")]


class ReviewIsolationTests(unittest.TestCase):
    def test_independent_rules_and_sides(self):
        code = b"def lesson():\n    total = 5 + 2\n    return total\n"
        for after in (code, code.replace(b"+", b"-")):
            for full in (False, True):
                with self.subTest(after=after, full=full):
                    report = review({"lesson.py": code}, {"lesson.py": after}, selections(after),
                                    before_records=selections(code), captures="X",
                                    facts="value,symbols", include_values=full)
                    self.assertEqual(len(report["items"]), 2)
                    facts = [row[side]["facts"] for row in report["items"]
                             for side in ("before", "after")]
                    for index, answer in enumerate(facts):
                        answer["symbols"]["symbols"][0]["name"] = str(index)
                        answer["value"]["reasons"].append(index)
                    for index, answer in enumerate(facts):
                        self.assertEqual(answer["symbols"]["symbols"][0]["name"], str(index))
                        self.assertEqual(answer["value"]["reasons"], [index])

    def test_unique_snapshot_keeps_fast_path(self):
        code = b"total = 7\nprint(total)\n"
        with patch("jstring.review._detach_facts", side_effect=AssertionError("unique answer")):
            report = review(None, {"lesson.py": code}, selections(code)[:1],
                            captures="X", facts="value,symbols", include_values=True)
        self.assertEqual(report["items"][0]["after"]["facts"]["value"]["value"], 7)

    def test_only_other_files_local_errors_are_independent(self):
        code = b"def lesson():\n    total = 5 + 2\n    return total\n"
        fixed = {"lesson.py": code, "other.py": b"def extra(): return 8\n"}
        broken = {**fixed, "other.py": b"def extra(): return 8+\n"}
        for left, right in ((fixed, broken), (broken, fixed), (broken, broken)):
            for facts in ("syntax", "symbols,control,flow", "dominance,ir,reaching"):
                report = review(left, right, facts=facts)
                self.assertEqual({r["file"] for r in report["sourceErrors"]}, {"other.py"})
                lesson, = [x for x in report["items"] if x["file"] == "lesson.py"]
                self.assertEqual(lesson["status"], "unchanged")
                self.assertTrue(all(x["needsReview"] for x in report["items"] if x["file"] == "other.py"))
            for facts in ("state", "calls", "syntax,calls", None):
                report = review(left, right, facts=facts)
                lesson, = [x for x in report["items"] if x["file"] == "lesson.py"]
                self.assertIn("source-errors", lesson["reasons"])
                self.assertTrue(lesson["needsReview"])

    def test_local_scope_still_checks_site_changes_and_broken_selection(self):
        code = b"def lesson():\n    total = 5 + 2\n    return total\n"
        before = {"lesson.py": code, "other.py": b"x = (\n"}
        after = {**before, "lesson.py": code.replace(b"5", b"6")}
        trial = review(before, after, selections(after["lesson.py"]), before_records=selections(code),
                       facts="syntax", captures="X")
        self.assertTrue(all(x["needsReview"] for x in trial["items"]))
        data = code + b"def extra(\n"
        files = {"lesson.py": data}
        trial = review(files, files, selections(data), before_records=selections(data),
                       facts="syntax", captures="X")
        for row in trial["items"]:
            self.assertIn("source-errors", row["reasons"])
            self.assertTrue(row["needsReview"])

    def test_grammar_inferred_header_cannot_ignore_an_unreadable_includer(self):
        base = {"note.h": b"int add(void) { return 1; }\n", "main.c": b'#include "note.h"\n'}
        after = {**base, "other.cpp": b"int call( {\n"}
        result = review(base, after, facts="syntax")
        header, = [i for i in result["items"] if i["file"] == "note.h"]
        self.assertIn("source-errors", header["reasons"])
        self.assertTrue(header["needsReview"])

    def test_same_node_has_one_scope_description_with_all_labels_intact(self):
        from jstring.review_scope import ScopeIndex

        code = b"def lesson():\n    total = 5 + 2\n    return total\n"
        files = {"lesson.py": code}
        rows = selections(code)
        calls = []
        original = ScopeIndex.describe

        def describe(scopes, node, language):
            calls.append(node)
            return original(scopes, node, language)

        with patch.object(ScopeIndex, "describe", describe):
            report = review(files, files, rows, captures="X", before_records=rows, facts="syntax")
        self.assertEqual(len(calls), 1)
        self.assertEqual([r["ruleId"] for r in report["items"]], ["sum", "difference"])
        self.assertTrue(all(r["status"] == "unchanged" for r in report["items"]))

    def test_ambiguous_positions_still_block_scope_pairing(self):
        code = b"def lesson():\n    total = 5 + 2\n    return total\n"
        files = {"lesson.py": code}
        pair = selections(code)[:1]
        for count1, count2 in ((2, 1), (1, 2), (2, 2)):
            report = review(files, files, pair * count2, before_records=pair * count1,
                            captures="X", facts="syntax")
            self.assertEqual(report["summary"]["byStatus"], {"unpaired": count1 + count2})
