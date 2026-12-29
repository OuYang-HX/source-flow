"""Synthetic SQL and mock responses only. No fixture files or candidate required."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import public_sql_lint as audit


DATA = """rule: ST10

panel:
  pass_str: |
    SELECT
        '布局 > 2' AS title,
        (grid.pad + 2) <= 12 AS visible
    FROM grid
shade:
  fail_str: |
    SELECT ink FROM swatches WHERE hue <> tint OR swatches.id = swatches.id
title:
  pass_str: |
    SELECT 7
configured:
  pass_str: |
    SELECT height FROM tile WHERE height >= 7
  configs:
    display:
      setting: size
""".encode()


def reply(site, status, **extra):
    a, b = site["span"]
    known = status != "unknown"
    fact = dict(kind="comparison-operands", status=status,
                complete=known, reasons=[] if known else ["opaque"],
                left=deepcopy(site["left"]) if known else None,
                right=deepcopy(site["right"]) if known else None,
                operator=site["operator"])
    fact.update(extra)
    answer = dict(file=audit.FILE, language="sql", line=site["line"], byteOffset=dict(start=a, end=b),
                  facts={audit.FACT: fact})
    return dict(id=site["id"], first=answer, repeat=deepcopy(answer))


def responses(manifest, rows):
    return dict(policy=audit.POLICY, querySha256=manifest["querySha256"],
                rows=rows, rowsSha256=audit._digest(rows))


class PublicSqlLintTests(unittest.TestCase):
    def setUp(self):
        self.manifest, self.tasks = audit.prepare(DATA)
        self.sites = [s for c in self.manifest["cases"] for s in c["sites"]]
        self.rows = [reply(s, k) for s, k in zip(self.sites, ("different", "different", "same", "unknown"))]

    def grade(self, rows):
        return audit.score(self.manifest, responses(self.manifest, rows))

    def test_literal_blocks_and_independent_utf8_positions(self):
        self.assertEqual(len(self.manifest["lineRoles"]), len(DATA.splitlines()))
        self.assertEqual([s["operator"] for s in self.sites], ["<=", "<>", "=", ">="])
        self.assertEqual([s["expected"] for s in self.sites], ["different", "different", "same", "protect"])
        first = self.sites[0]
        data = next(t["sql"].encode() for t in self.tasks if t["id"] == first["id"])
        self.assertEqual(data[slice(*first["span"])], b"(grid.pad + 2) <= 12")
        start = first["left"]["byteOffset"]["start"]
        self.assertEqual(start, data.index(b"(grid.pad"))
        self.assertEqual(first["line"], 3)
        self.assertEqual(self.manifest["counts"]["noTarget"], 1)
        self.assertEqual(self.sites[-1]["protect"], ["unrendered-config"])

    def test_blind_queries_and_two_calls_per_target(self):
        calls = []

        class Fake:
            def __init__(self, sources):
                self.sources = sources

            def at(self, file, start, end, *, facts):
                calls.append((file, start, end, facts))
                return {"size": len(self.sources[file])}

        self.assertTrue(all(set(row) == {"id", "file", "span", "sql"} for row in self.tasks))
        forward = audit.predict(self.tasks, Fake)
        self.assertEqual(len(calls), 2 * len(self.tasks))
        self.assertTrue(all(f == "subject.sql" and k == "comparands" for f, _, _, k in calls))
        backward = audit.predict(self.tasks, Fake, reverse=True)
        self.assertEqual(forward["rowsSha256"], backward["rowsSha256"])
        self.assertEqual(audit.score(self.manifest, forward)["summary"]["observations"], {"misaligned": 4})

    def test_separate_position_semantics_from_rule_labels(self):
        report = self.grade(self.rows)
        self.assertEqual(report["summary"]["observations"], dict(same=1, different=2, unknown=1))
        self.assertEqual([r["decision"] for r in report["cases"]], ["pass", "fail", "no-target", "unresolved"])
        self.assertEqual(report["summary"]["sites"]["protect"], {"abstained": 1})
        self.rows[1] = reply(self.sites[1], "unknown")
        partial = self.grade(self.rows)["cases"][1]
        self.assertEqual((partial["decision"], partial["incomplete"]), ("fail", 1))
        self.rows[2] = reply(self.sites[2], "same", assumptions=["requires input"])
        result = self.grade(self.rows)
        self.assertEqual(result["sites"][2]["grade"], "conditional-same")
        self.assertEqual(result["cases"][1]["decision"], "unresolved")

    def test_wrong_evidence_is_never_silence(self):
        site = self.sites[0]
        for change in (dict(left=site["right"]), dict(right=None), dict(operator="="),
                       dict(line=True), dict(byteOffset={"start": 0, "end": 1})):
            self.assertEqual(audit.classify(site, reply(site, "different", **change))[0], "misaligned")
        for change in (dict(complete=1), dict(reasons=["doubt"]), dict(assumptions=None), dict(kind="other")):
            self.assertEqual(audit.classify(site, reply(site, "same", **change))[0], "invalid")
        self.rows[0]["repeat"]["language"] = "other"
        self.rows[3] = reply(self.sites[3], "same")
        report = self.grade(self.rows)
        self.assertEqual([report["sites"][i]["grade"] for i in (0, 3)], ["unstable", "overclaimed"])
        self.assertEqual(report["cases"][3]["decision"], "unresolved")

    def test_dropped_duplicate_extra_and_error_rows(self):
        rows = [self.rows[0], self.rows[0], dict(id=self.rows[2]["id"], exception="ValueError"), dict(id="extra")]
        report = self.grade(rows)
        self.assertEqual(report["summary"]["observations"], dict(duplicate=1, missing=2, error=1))
        self.assertEqual(report["extras"], ["extra"])
        self.assertEqual(report["summary"]["counted"], 4)
        self.assertEqual(report["summary"]["positions"], 4)

    def test_regressions_and_fixture_integrity(self):
        original = self.grade(self.rows)
        self.rows[2] = reply(self.sites[2], "different")
        self.rows[3] = reply(self.sites[3], "different")
        changed = self.grade(self.rows)
        losses = audit.transitions(original, changed)
        self.assertEqual(len(losses["cases"]["regressions"]), 1)
        self.assertEqual(len(losses["sites"]["regressions"]), 2)
        changed["manifestSha256"] = "other"
        with self.assertRaises(ValueError):
            audit.transitions(original, changed)
        forged = responses(self.manifest, self.rows)
        forged["rows"].clear()
        with self.assertRaises(ValueError):
            audit.score(self.manifest, forged)
        with TemporaryDirectory() as path:
            directory = Path(path)
            (directory / "ST10.yml").write_bytes(DATA)
            with self.assertRaises(ValueError):
                audit.load_fixture(directory)

    def test_no_partial_fixture_interpretation(self):
        for data in (DATA.replace(b"pass_str: |", b"pass_str: !!tag"),
                     DATA.replace(b"shade:", b"title:"), DATA + b"extra:\n"):
            with self.assertRaises(ValueError):
                audit.prepare(data)
