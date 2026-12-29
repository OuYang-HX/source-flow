"""Policy, byte identity and independent accounting for the Juliet experiment."""
from __future__ import annotations

import csv
from dataclasses import replace
from io import StringIO
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.cwe import experiment as ex
from evaluation.cwe.__main__ import write_csv
from evaluation.cwe.juliet import Case, load_juliet
from jstring.symbols import Symbols

FILE = "Fixture0042.java"
DATA = "/* 宽 */ class Panel { int size(){ int n=4; return 12 / n; } }\r\n".encode()
AT = DATA.rindex(b"n;")
REFERENCE = Path(__file__).resolve().parents[1] / "evaluation" / "cwe" / "reference.csv"
CURRENT = REFERENCE.parent / "results" / "catalog" / "primitive-fields.csv"


def capture(start, end):
    return {"text": DATA[start:end].decode(), "range": {"byteOffset": {"start": start, "end": end}}}


def record():
    return {**capture(DATA.index(b"12"), AT + 1), "file": ".\\" + FILE, "language": "Java",
            "ruleId": "juliet-369", "metaVariables": {"single": {"V": capture(AT, AT + 1)}}}


class ExperimentTests(unittest.TestCase):
    def test_integer_and_null_proofs_are_distinct(self):
        def point(value, kind="integer", **kw):
            return {"state": dict(kind=kind, value=value, complete=True, **kw)}

        def bounds(lo, hi):
            return {"constraints": {"kind": "integer", "complete": True,
                                    "interval": {"lower": lo, "upper": hi}}}

        for facts in (point(-1), point([-3, 1], "finite", elementKind="integer"),
                      bounds(None, -1), bounds(1, None)):
            self.assertTrue(ex.disposition(369, facts).startswith("drop:"))
        for facts in (point(0), point(True), point("2", "string"), bounds(3, -3),
                      point([0, 1], "finite", elementKind="integer"), bounds(-1, 2),
                      point([], "finite", elementKind="integer"),
                      {"state": {"complete": False, "value": 1, "kind": "integer"}}, {}):
            self.assertTrue(ex.disposition(369, facts).startswith("keep:"))
        for status, complete, keep in (("non-null", True, False), ("non-null", False, True),
                                       ("null", True, True), ("maybe", True, True)):
            f = {"constraints": {"nullness": status, "complete": complete}}
            self.assertEqual(ex.disposition(476, f).startswith("keep:"), keep)
            self.assertEqual(ex.disposition(369, f), "keep:unknown")

    def test_captures_use_bytes_and_reject_wrong_snapshots(self):
        def parse(*rows):
            stream = b"\n".join(json.dumps(row).encode() for row in rows)
            return ex.read_sites(stream, {FILE: DATA})

        site, = parse(record())
        self.assertEqual(site, ex.Site(FILE, 369, AT, AT + 1))
        self.assertEqual(ex.inspect_sites({FILE: DATA}, (site,))[site].action, "drop:nonzero")
        for changes in ({"text": "11 / n"}, {"file": "wrong.java"}, {"ruleId": "unknown"},
                        {"metaVariables": {"single": {}}},
                        {"metaVariables": {"single": {"V": capture(0, 1)}}}):
            with self.assertRaises(ValueError):
                parse({**record(), **changes})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse(record(), record())

    def test_multi_site_defers_even_when_both_values_are_known(self):
        text = b'class Box { int size(){String s="x";return s.length()+s.length();} }'
        sites = tuple(ex.Site(FILE, 476, p, p + 1)
                      for p in (text.index(b"s.length"), text.rindex(b"s.length")))
        observations = ex.inspect_sites({FILE: text}, sites)
        self.assertTrue(all(d.signal == "drop:non-null" and d.action == "keep:multi-site"
                            for d in observations.values()))
        case = Case("x", text, 476, "01", "example", "size", True, text.index(b"int"), len(text), (1,))
        data = ex.evaluate([case], {"x": FILE}, observations)
        self.assertEqual(data["overall"]["combined"]["tp"], 1)
        self.assertEqual(data["pointOnly"]["overall"]["combined"]["fn"], 1)
        self.assertEqual(data["manifestOverlap"]["combinedLines"], 1)
        no_hits = ex.evaluate([case], {"x": FILE}, {})
        self.assertEqual(no_hits["overall"]["baseline"]["fn"], 1)
        self.assertEqual(no_hits["overall"]["delta"]["lostPositives"], 0)
        with self.assertRaises(ValueError):
            ex.evaluate([replace(case, start=0)], {"x": FILE}, observations)

    def test_guarded_must_be_a_subset(self):
        site = ex.Site(FILE, 369, AT, AT + 1)
        with patch.object(ex, "_scan", side_effect=lambda exe, text, *_: (site,) if text == "g" else ()):
            with self.assertRaisesRegex(ValueError, "diverged"):
                ex._measure("fake", {"basic": "b", "guarded": "g"}, None, {FILE: DATA}, 1)

    def test_published_counts_from_individual_methods(self):
        with REFERENCE.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), len({r["key"] for r in rows}))
        positive = [r for r in rows if r["positive"] == "1"]
        self.assertEqual((len(rows), len(positive)), (781, 195))
        for profile, raw, kept in (("basic", 751, 695), ("guarded", 503, 447)):
            self.assertEqual(sum(int(r[profile + "_sites"]) > 0 for r in rows), raw)
            self.assertEqual(sum(int(r[profile + "_kept"]) > 0 for r in rows), kept)
            self.assertTrue(all(int(r[profile + "_kept"]) > 0 for r in positive))
            missed = [r for r in positive if r[profile + "_point_only"] == "0"]
            self.assertEqual(len(missed), 17)
            self.assertEqual({r["key"].split("/")[1] for r in missed}, {"null_check_after_deref"})


@unittest.skipUnless(os.getenv("AST_GREP") and os.getenv("JULIET_JAVA_ZIP"),
                     "set AST_GREP and JULIET_JAVA_ZIP for the fixed NIST corpus")
class CorpusTests(unittest.TestCase):
    def test_real_pair_and_blinded_method_names(self):
        archive, cli = Path(os.environ["JULIET_JAVA_ZIP"]), os.environ["AST_GREP"]
        # Keep the published, pre-field ablation and all its assertions alive.
        with patch.object(Symbols, "primitive_literal", return_value=None):
            results = ex.experiment(archive, cli, rounds=1, details=True)
        stream = StringIO()
        write_csv(results, stream)
        self.assertEqual(stream.getvalue(), REFERENCE.read_text(encoding="utf-8"))
        data = results["dataset"]
        self.assertEqual([data[k] for k in ("manifest_testcases", "selected_files", "positive",
                                           "negative", "selected_methods", "flaw_lines")],
                         [28881, 195, 195, 586, 781, 339])
        for profile, (raw, kept, fp) in {"basic": (828, 772, 500), "guarded": (564, 508, 252)}.items():
            item = results["profiles"][profile]
            group = item["overall"]
            self.assertEqual(group["baseline"]["sites"], raw)
            self.assertEqual(group["combined"]["sites"], kept)
            self.assertEqual((group["combined"]["tp"], group["combined"]["fp"]), (195, fp))
            self.assertEqual(item["manifestOverlap"]["combinedMethods"], 178)
            self.assertEqual(item["pointOnly"]["overall"]["combined"]["fn"], 17)
            self.assertEqual(len(item["methods"]), 781)
        # Preserve all coordinates. The scorer joins by method offset after predictions.
        cases, stats = load_juliet(archive)
        renamed = [replace(c, source=c.source.replace(b"good", b"unit").replace(b"bad", b"run"))
                   for c in cases]
        with patch.object(ex, "load_juliet", return_value=(renamed, stats)), \
                patch.object(Symbols, "primitive_literal", return_value=None):
            blind = ex.experiment(archive, cli, rounds=1, details=True)
        self.assertEqual(results["profiles"], blind["profiles"])

    def test_current_results_and_blinded_method_names(self):
        archive, cli = Path(os.environ["JULIET_JAVA_ZIP"]), os.environ["AST_GREP"]
        results = ex.experiment(archive, cli, rounds=1, details=True)
        stream = StringIO()
        write_csv(results, stream)
        self.assertEqual(stream.getvalue(), CURRENT.read_text("utf-8"))
        cases, stats = load_juliet(archive)
        renamed = [replace(c, source=c.source.replace(b"good", b"unit").replace(b"bad", b"run"))
                   for c in cases]
        with patch.object(ex, "load_juliet", return_value=(renamed, stats)):
            blind = ex.experiment(archive, cli, rounds=1, details=True)
        self.assertEqual(results["profiles"], blind["profiles"])
        for profile, (raw, kept, fp) in {"basic": (828, 744, 472), "guarded": (564, 480, 224)}.items():
            item = results["profiles"][profile]
            group = item["overall"]
            self.assertEqual(group["baseline"]["sites"], raw)
            self.assertEqual(group["combined"]["sites"], kept)
            self.assertEqual((group["combined"]["tp"], group["combined"]["fp"]), (195, fp))
            self.assertEqual(item["manifestOverlap"]["combinedMethods"], 178)
            self.assertEqual(item["pointOnly"]["overall"]["combined"]["fn"], 17)
            self.assertEqual(len(item["methods"]), 781)
        with REFERENCE.open(encoding="utf-8", newline="") as old:
            before = list(csv.DictReader(old))
        changed = []
        for a, b in zip(before, csv.DictReader(StringIO(stream.getvalue())), strict=True):
            for col in ("key", "positive", "flaw_lines", "basic_sites", "guarded_sites",
                        "basic_lines", "guarded_lines"):
                self.assertEqual(a[col], b[col])
            if a != b:
                self.assertEqual(a["positive"], "0")
                for name in ("basic_kept", "guarded_kept"):
                    self.assertEqual((a[name], b[name]), ("1", "0"))
                changed.append(a["key"])
        self.assertEqual(len(changed), 28)
