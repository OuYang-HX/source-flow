"""Cross-check locked answers and the new catalog with no external data."""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from evaluation.quality import catalog, evidence, lexical, lexical_evidence, lexical_history
from jstring.cli import main
from jstring.inspection import SPECIALIZED, STANDARD

PUBLISHED = evidence.ROOT / "results" / "lexical"


class LexicalTrials(TestCase):
    def test_immutable_history_and_fresh_predictions(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            report = lexical.run(out)
            before = json.loads((PUBLISHED / "summary.json").read_bytes())
            self.assertEqual(report["lock"], before["lock"])
            for name in ("uses", "truth", "units", "go", "extensions"):
                self.assertEqual(json.loads(json.dumps(report[name])), before[name])
            for file, fingerprint in report["evidence"].items():
                self.assertEqual(fingerprint, before["evidence"][file], file)
            self.assertEqual(report["truth"]["normal"]["outcomes"]["unknown"], 11)
            self.assertEqual(report["truth"]["closures"]["outcomes"],
                             dict(unconditional=167, conditional=34, protected=51))
            self.assertEqual(report["uses"]["independent"]["use_paths"]["evidence"],
                             dict(exact=177, opaque=7))
            with self.assertRaisesRegex(ValueError, "new output"):
                lexical.run(out)

    def test_failures_and_regression_are_still_counted(self):
        attempts = lexical._archive()
        for name, panel in attempts.items():
            prior = panel["runs"][panel["first"]]
            final = panel["runs"]["v12"]
            self.assertEqual(len(prior["statuses"]), len(final["statuses"]))
            self.assertEqual(sum(Counter(final["statuses"]).values()),
                             sum(lexical_history.transition(prior["statuses"], final["statuses"]).values()))
        bindings = attempts["bindings"]["runs"]
        self.assertEqual(bindings["v2"]["counts"]["false-constant"], 13)
        self.assertEqual(bindings["v3"]["counts"]["false-constant"], 39)
        self.assertEqual(attempts["expressions"]["runs"]["v4"]["delta"]["conditional/unresolved"], 1)
        self.assertEqual(attempts["closures"]["runs"]["v9"]["counts"]["unresolved"], 141)
        self.assertEqual(attempts["heap"]["runs"]["v6"]["counts"]["unresolved"], 26)
        with self.assertRaises(ValueError):
            lexical_history.transition(["conditional"], [])

    def test_evidence_is_directional_and_two_sided(self):
        extra, detail = lexical_evidence.extend(PUBLISHED)
        self.assertEqual(Counter(r["cwe"] for r in extra), {135: 8, 192: 3, 194: 3})
        self.assertEqual(detail["excluded"]["contract/some-different"], 77)
        self.assertEqual(detail["excluded"]["contract/same-mode"], 331)
        self.assertEqual(detail["excluded"]["widening/guard"], 128)
        self.assertEqual(sum(r["positive"] for r in extra), 111)
        self.assertEqual(sum(r["negative"] for r in extra), 215)
        self.assertTrue(all(r["positive"] and r["negative"] for r in extra))
        _, previous = catalog.assemble(evidence.ROOT/"results"/"contexts")
        rows, facts = catalog.assemble(PUBLISHED)
        self.assertEqual(sorted([*previous.values(), *extra], key=lambda r:(r["cwe"],r["language"])),
                         list(facts.values()))
        self.assertEqual(catalog.export(rows), (PUBLISHED/"overview.csv").read_bytes())
        self.assertEqual(catalog.summarize(rows)["cells"],
                         dict(fact=89, juliet=6, open=9503, outside=263, pair=666))
        self.assertEqual(catalog.summarize(rows)["anyExercise"], 108)
        self.assertEqual(catalog.lookup(194, "java", PUBLISHED)["exerciseStatus"], "fact")

    def test_publish_only_verified_response_digests(self):
        report = json.loads((PUBLISHED/"summary.json").read_bytes())
        self.assertEqual(len(report["evidence"]), 30)
        for file, fingerprint in report["evidence"].items():
            if (PUBLISHED/file).exists():
                self.assertEqual(sha256((PUBLISHED/file).read_bytes()).hexdigest(), fingerprint, file)
        self.assertEqual(report["lint"]["go"]["counts"]["numeric/want-numeric/compound"], {"exact":16})
        for item in report["lint"].values():
            self.assertEqual(item["changes"], dict(answers=[], projection=[]))
        self.assertEqual(report["typescript"]["paired"], {
            "range/unknown/-":12, "start/plain/agree":18, "start/unknown/-":42})

    def test_usage_is_explicit_and_measured_in_bytes(self):
        options = {"truth", "use_paths", "shift_operands", "text_units", "extensions"}
        self.assertTrue(options.issubset(SPECIALIZED))
        self.assertFalse(options.intersection(STANDARD))
        self.assertEqual(len(STANDARD), 16)
        with TemporaryDirectory() as folder:
            file = Path(folder) / "Page.py"
            expr = 'len("字🌕")'.encode()
            file.write_bytes(expr)
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["inspect", str(file), "--start","0", "--end", str(len(expr)),
                                       "--facts","text_units","--text-unit","utf8-bytes"]), 0)
            fact = json.loads(out.getvalue())["facts"]["text_units"]
            self.assertEqual((fact["count"], fact["comparison"]["count"]), (2, 7))
