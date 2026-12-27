"""Replay saved matches and compare selected UI captions in two source snapshots."""
import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from jstring import Evaluator
from jstring.review import review


ROOT = Path(__file__).resolve().parents[1]


def rows(files):
    # Construct byte-exact records for the simple caption calls in these fixtures.
    def span(match, i):
        offsets = {"start": match.start(i), "end": match.end(i)}
        return {"text": match[i].decode(), "range": {"byteOffset": offsets}}

    result = []
    for path, data in files.items():
        for match in re.finditer(rb"caption\(([^()\n]+)\)", data):
            result.append(dict(span(match, 0), file=path, ruleId="caption",
                               metaVariables={"single": {"TITLE": span(match, 1)}}))
    return result


class ReviewTests(unittest.TestCase):
    def test_stored_matches_keep_unknowns_and_suppress_only_verified_facts(self):
        for package, known, unknown in [("linked", 11, 5), ("polyglot", 12, 2)]:
            folder = ROOT / "examples" / package
            files = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in folder.glob("*/*")
                     if p.is_file() and p.suffix != ".yml"}
            saved = (folder / "matches.ndjson").read_text(encoding="utf-8")
            records = [json.loads(line) for line in saved.splitlines()]
            for old in [records, None]:
                with self.subTest(package=package, paired=old is not None):
                    report = review(files, files, records, before_records=old, captures="TITLE")
                    self.assertEqual(report["sourceErrors"], [])
                    self.assertEqual(report["summary"]["byStatus"], {"unchanged": known, "unresolved": unknown})
                    self.assertEqual(report["summary"]["needsReview"], unknown)
                    for item in report["items"]:
                        self.assertEqual(item["needsReview"], item["after"]["kind"] == "unknown")
                        self.assertNotIn("values", item["after"])

    def test_unedited_caller_rechecks_dependency_and_evidence(self):
        old = {"panel.py": b'import labels\ncaption(labels.TITLE)\n',
               "labels.py": b'TITLE = "Home"\n'}
        for title, changed in [(b'"News"', True), (b"'Home'", False)]:
            new = {**old, "labels.py": b'TITLE = ' + title + b'\n'}
            report = review(old, new, rows(new), captures={"caption": "$TITLE"})
            self.assertEqual(report["changedFiles"], ["labels.py"])
            item, = report["items"]
            self.assertEqual(item["status"], "impacted")
            self.assertEqual("value-changed" in item["reasons"], changed)
            self.assertIn("evidence-changed", item["reasons"])
            self.assertNotIn("Home", json.dumps(report))

    def test_paired_edits_additions_and_removals(self):
        old = {"Page.java": b'class Page { void show(){ caption("A"); } }',
               "old.py": b'caption("Old")'}
        new = {"Page.java": old["Page.java"].replace(b'"A"', b'"B"'), "new.py": b'caption("New")'}
        report = review(old, new, rows(new), captures="TITLE", before_records=rows(old), include_values=True)
        self.assertEqual(report["summary"]["byStatus"], {"added": 1, "changed": 1, "removed": 1})
        changed = next(i for i in report["items"] if i["file"] == "Page.java")
        self.assertEqual(changed["before"]["values"], ["A"])
        self.assertEqual(changed["after"]["values"], ["B"])
        self.assertEqual(changed["after"]["scope"], ["Page", "show"])
        self.assertIn("position-not-mapped", changed["reasons"])
        self.assertEqual(review(None, new, rows(new), captures="TITLE")["summary"]["byStatus"], {"added": 2})

    def test_line_shift_and_enclosing_scope_change(self):
        old = {"Page.java": b'class Page { void show(){\n  caption("Title");\n} }\n'}
        new = {"Page.java": '// 标题\n'.encode() + old["Page.java"]}
        item, = review(old, new, rows(new), captures="TITLE")["items"]
        self.assertEqual(item["status"], "unchanged")
        self.assertEqual((item["before"]["line"], item["after"]["line"]), (2, 3))
        new["Page.java"] = new["Page.java"].replace(b"show", b"refresh")
        item, = review(old, new, rows(new), captures="TITLE")["items"]
        self.assertEqual(item["status"], "impacted")
        self.assertIn("scope-changed", item["reasons"])

    def test_line_limit_keeps_head_match(self):
        old = {"ui.py": b'caption("Title")\n'}
        new = {"ui.py": b"\n" * 50_000 + old["ui.py"]}
        report = review(old, new, rows(new), captures="TITLE")
        self.assertEqual(report["mappingLimited"], ["ui.py"])
        self.assertEqual(report["summary"]["byStatus"], {"unpaired": 1})
        self.assertTrue(report["items"][0]["needsReview"])

    def test_repeated_sites_do_not_pair_by_ordinal(self):
        old = {"ui.py": b'def show():\n    caption("One")\n    caption("Two")\n'}
        new = {"ui.py": old["ui.py"].replace(b"One", b"A").replace(b"Two", b"B")}
        report = review(old, new, rows(new), captures="TITLE", before_records=rows(old))
        self.assertEqual(report["summary"]["byStatus"], {"unpaired": 4})
        self.assertEqual(report["summary"]["needsReview"], 4)

    def test_incomplete_evidence_and_source_errors_remain_visible(self):
        for data, reason in [
            (b't = "Home"\n' + b't += "!"\n' * 100 + b'caption(t)', "after-truncated"),
            (b'caption("Home")\ndef incomplete(', "source-errors"),
        ]:
            files = {"ui.py": data}
            report = review(files, files, rows(files), captures="TITLE")
            item, = report["items"]
            self.assertEqual(item["status"], "unresolved")
            self.assertIn(reason, item["reasons"])
            self.assertTrue(item["needsReview"])

    def test_only_changed_language_groups_need_second_evaluation(self):
        old = {"screen.ts": b'import {TITLE} from "./labels.js"; caption(TITLE);',
               "labels.js": b'export const TITLE = "Home";',
               "ui.py": b'caption("Page")'}
        new = {**old, "labels.js": b'export const TITLE = "View";'}
        with patch.object(Evaluator, "at_many", autospec=True, side_effect=Evaluator.at_many) as calls:
            report = review(old, new, rows(new), captures="TITLE", include_values=True)
        evaluated = [call.args[1] for call in calls.call_args_list]
        self.assertEqual(evaluated.count("ui.py"), 1)
        self.assertEqual(evaluated.count("screen.ts"), 2)
        changed, same = report["items"]
        self.assertEqual(changed["before"]["values"], ["Home"])
        self.assertEqual(changed["after"]["values"], ["View"])
        self.assertEqual(same["status"], "unchanged")

    def test_record_and_snapshot_validation(self):
        files = {"ui.py": b'caption("Home")'}
        row, = rows(files)
        for invalid in [dict(row, text="stale"), dict(row, file="../ui.py"),
                        dict(row, language="Java"), dict(row, file="absent.py")]:
            with self.assertRaisesRegex(ValueError, "after record 1"):
                review(files, files, [invalid], captures="TITLE")
        with self.assertRaisesRegex(ValueError, "before record 1: record limit"):
            review(files, files, [row], before_records=[row], captures="TITLE", max_records=1)
        with self.assertRaisesRegex(ValueError, "baseline"):
            review(None, files, [row], before_records=[row], captures="TITLE")
