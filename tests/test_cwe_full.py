"""End-to-end public benchmark contracts on tiny inert Java examples."""
from collections import Counter
import csv
from dataclasses import replace
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from evaluation.cwe import full, measure, probe
from evaluation.cwe.suite import Member, SuiteCase

NAME = "F00001_0.java"
DATA = ('package example;\r\n/* 界 */ class View {\r\n'
        '  void bad() { int n=0; emit(n); int x=12/n; }\r\n'
        '  void good1() { int n=3; emit(n); int x=12/n; }\r\n'
        '  void good2() {}\r\n}\r\n').encode()
CASE = SuiteCase(1, 369, (Member("Java/src/CWE369_Demo__int_test_01.java", (3,)),))


def markers(data=DATA):
    hits = [probe.Capture(0, data.index(b";") + 1, probe.PACKAGE)]
    for token in (b"emit(", b"12/"):
        start = 0
        while (offset := data.find(token, start)) != -1:
            at = offset + len(token)
            hits.append(probe.Capture(at, at + 1, probe.ARGUMENT if token == b"emit(" else "juliet-369"))
            start = at + 1
    return sorted(hits)


def fake_stream(hits):
    rows = []
    for s in hits:
        region = {"range": {"byteOffset": {"start": s.start, "end": s.end}},
                  "text": DATA[s.start:s.end].decode()}
        rows.append(json.dumps(dict(region, file=".\\" + NAME, language="Java", ruleId=s.rule,
                                    metaVariables={"single": {"V": region}})).encode())
    return b"\n".join(rows)


class FullTests(unittest.TestCase):
    def test_exact_windows_paths_crlf_and_strict_guard_subset(self):
        def parse(hits):
            return probe.parse_records(fake_stream(hits), {NAME: DATA})
        hits = markers()
        self.assertEqual(parse(reversed(hits)), {NAME: hits})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse(hits + hits)
        with self.assertRaisesRegex(ValueError, "package"):
            parse(hits[1:])
        with self.assertRaisesRegex(ValueError, "added"):
            parse([hits[0], replace(hits[-1], rule="guard-369")])
        with self.assertRaisesRegex(ValueError, "range"):
            probe.parse_records(fake_stream(hits), {NAME: b" " + DATA})

    def test_no_label_dependency_and_zero_hit_denominator(self):
        roots, obs = probe.inspect({NAME: DATA}, {NAME: markers()})
        masked = DATA.replace(b"bad", b"abc").replace(b"good", b"abcd")
        _, blind = probe.inspect({NAME: masked}, {NAME: markers(masked)})
        self.assertEqual(probe.fingerprint(obs), probe.fingerprint(blind))
        r = measure.record(CASE, roots, obs)
        self.assertEqual(r["counts"]["fixedArguments"], 2)
        self.assertEqual(r["counts"]["allFixedPositive"], 1)
        self.assertEqual(r["counts"]["basicOverlap"], 1)
        self.assertEqual(r["counts"]["basicRetainedOverlap"], 1)
        basic = measure.summarize([r], "basic")
        self.assertEqual(basic["overall"]["methods"], 3)
        self.assertEqual(basic["overall"]["baseline"]["fp"], 1)
        self.assertEqual(basic["overall"]["combined"]["tn"], 2)
        self.assertFalse(basic["lost"])
        # No guard captures supplied. Both baselines still have denominators.
        guarded = measure.summarize([r], "guarded")["overall"]
        self.assertEqual(guarded["combined"]["fn"], 1)
        self.assertEqual(guarded["delta"]["lostPositives"], 0)

    def test_unmarked_positive_and_unsupported_categories(self):
        roots, obs = probe.inspect({NAME: DATA}, {NAME: markers()})
        unmarked = replace(CASE, files=(replace(CASE.files[0], lines=()),))
        r = measure.record(unmarked, roots, obs)
        self.assertEqual(r["counts"]["annotatedCases"], 0)
        self.assertEqual(measure.summarize([r], "basic")["byAnnotation"]["unmarked"]["positives"], 1)
        other = measure.record(replace(CASE, cwe=563), roots, obs)
        self.assertEqual(other["profiles"], {})
        self.assertEqual(other["counts"]["basicSites"], 2)
        self.assertEqual(measure.summarize([other], "basic")["overall"]["methods"], 0)
        with TemporaryDirectory() as d:
            csv_path = Path(d) / "coverage.csv"
            full.coverage_csv({"coverage": measure.totals([other]),
                               "profiles": {p: measure.summarize([other], p) for p in measure.PROFILES}}, csv_path)
            with csv_path.open(encoding="utf8") as f:
                row, = csv.DictReader(f)
            self.assertEqual(row["modeled"], "0")
            self.assertEqual(row["guarded_combined_fn"], "")

    def test_size_needs_validation_as_well_as_a_positive_value(self):
        def actions(condition, statement="a=new int[n];", shape="if(TEST){BODY}"):
            branch = shape.replace("TEST", condition).replace("BODY", statement)
            raw = ("package ex; class P { void draw(int other) { "
                   "int n=100; int[] a=null; " + branch + " } }").encode()
            pos = raw.index(b"[n]") + 1
            hits = [markers(raw)[0], probe.Capture(pos, pos+1, "op-size")]
            _, observations = probe.inspect({NAME: raw}, {NAME: hits})
            (site, action), = probe.decisions(observations, True)
            return site.signal, action
        weak = ("drop:positive-length", "keep:length-check")
        self.assertEqual(actions("n>=0"), weak)
        for condition in ("n > 0", "0 < n", "1 <= n", "n >= 1"):
            self.assertEqual(actions(condition), ("drop:positive-length", "drop:positive-length"))
        for condition in ("n >= 0", "other > 0", "n > 0 || other > 2", "n != 0"):
            self.assertTrue(actions(condition)[1].startswith("keep:"))
        self.assertTrue(actions("n>0", "n=2; a=new int[n];")[1].startswith("keep:"))
        self.assertTrue(actions("other>0", shape="if(TEST){}else{BODY}")[1].startswith("keep:"))

    def test_multiple_sites_deferred_only_in_same_method_file_and_category(self):
        o = probe.Observation(0, 5, 7, probe.Capture(12, 13, "juliet-369"), "drop:nonzero", True)
        second = replace(o, site=replace(o.site, start=24, end=25), guarded=False)
        items = [o, second, replace(o, file=1), replace(o, method=9),
                 replace(o, site=replace(o.site, rule="juliet-476"), signal="drop:non-null")]
        self.assertEqual(sum(a == "keep:multi-site" for _, a in probe.decisions(items, False)), 2)
        self.assertTrue(all(a.startswith("drop:") for _, a in probe.decisions(items, True)))

    @unittest.skipUnless(os.environ.get("AST_GREP"), "set AST_GREP to exercise the real CLI")
    def test_combined_rules_on_original_bytes_and_neutral_names(self):
        with TemporaryDirectory() as d:
            rules = Path(d) / "rules.yml"
            rules.write_bytes(probe.rule_text().encode())
            with ZipFile(Path(d) / "fixture.zip", "w") as z:
                z.writestr(CASE.files[0].path, DATA)
                cli = os.environ["AST_GREP"]
                if os.path.dirname(cli):
                    cli = str(Path(cli).resolve())
                r, = full._batch(z, [CASE], cli, rules, Counter())
        self.assertEqual(r["counts"]["arguments"], 2)
        for p in measure.PROFILES:
            self.assertEqual(r["profiles"][p]["scenarios"],
                             {"bad": [1, 1, 1], "good1": [1, 0, 0], "good2": [0, 0, 0]})
