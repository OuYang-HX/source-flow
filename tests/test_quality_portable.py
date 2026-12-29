"""Recount every portable selection, including mixed and out-of-scope questions."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import benchmark, catalog, equivalent, evidence, portable, portable_evidence as pe

PUBLISHED = evidence.ROOT / "results" / "portable"


class PortableEvidence(unittest.TestCase):
    def test_original_predictions_and_unchanged_observations(self):
        locks, original = portable.manifest()
        old = PUBLISHED / "original"
        self.assertEqual({p.stem for p in old.glob("*.json")}, set(locks))
        for key, digest in original["first"].items():
            self.assertEqual(sha256((old / (key + ".json")).read_bytes()).hexdigest(), digest)
        ext = json.loads((old / "portable_extensions.json").read_bytes())
        self.assertEqual(ext["scores"]["total"], dict(abstained=126, selections=370, unknown=244))
        self.assertEqual(ext["conversionsSha256"],
                         json.loads((PUBLISHED / "portable_extensions.json").read_bytes())["conversionsSha256"])

    def test_reproduce_every_public_contract_and_control(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            status = portable.run(path)
            self.assertEqual(status["sites"], 864)
            panels = status["panels"]
            self.assertEqual(sum((Counter(panel["access"]) for panel in panels.values()), Counter()),
                             {"public": 854, "direct-only": 10})
            self.assertEqual(panels["argument_origins"]["outcomes"], dict(matched=48, partial=10, abstained=3))
            self.assertEqual(panels["c_argument_origins"]["outcomes"], dict(matched=38, partial=10, abstained=5))
            self.assertEqual(panels["portable_text"]["outcomes"], dict(matched=284, protected=96))
            self.assertEqual(panels["portable_extensions"]["outcomes"], dict(exact=244, abstained=126))
            self.assertEqual(pe.extend(path), pe.extend(PUBLISHED))
            with self.assertRaises(ValueError):
                portable.run(path)
            packet = path / "portable_extensions-assessed.json"
            packet.write_bytes(packet.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                pe.extend(path)

    def test_published_projection_has_no_repeated_question_or_filled_parent(self):
        rows, report = pe.extend(PUBLISHED)
        self.assertEqual(report["distinctSelections"], 334)
        self.assertEqual(report["excluded"]["extensions/mixed"], 48)
        self.assertEqual(report["excluded"]["text/alternate-unit"], 176)
        self.assertEqual(report["excluded"]["call/variable-java"], 16)
        self.assertEqual(sum(report["excluded"].values()), 530)
        self.assertEqual({(x["cwe"], x["language"]): (x["positive"], x["negative"]) for x in rows},
                         {(135, "c"): (16, 14), (135, "cpp"): (31, 27), (192, "c"): (24, 24),
                          (192, "cpp"): (25, 25), (194, "c"): (24, 24), (194, "cpp"): (25, 25),
                          (683, "c"): (8, 4), (683, "java"): (13, 7), (688, "c"): (13, 5)})
        self.assertEqual(sum(r["positiveMissed"] + r["negativeRetained"] + r["unknown"] for r in rows), 0)
        _, previous = catalog.assemble(evidence.ROOT / "results" / "structural")
        matrix, combined = catalog.assemble(PUBLISHED)
        self.assertEqual(list(combined.values()),
                         sorted([*previous.values(), *rows], key=lambda x: (x["cwe"], x["language"])))
        self.assertEqual(catalog.export(matrix), (PUBLISHED / "overview.csv").read_bytes())
        totals = catalog.summarize(matrix)
        self.assertEqual(totals["cells"], dict(fact=126, juliet=6, pair=666, outside=263, open=9466))
        self.assertEqual(totals["codes"], dict(fact=42, syntax=79, scored=6, open=830))
        self.assertEqual(totals["explicitlyNamed"], dict(fact=19, juliet=3, pair=67, open=302))

    def test_scores_reject_duplicate_positions_and_keep_uncertainty(self):
        selected = pe._Selections()
        key = ("a.cpp", "A", 0, 1)
        selected.record(135, key, False, None)
        with self.assertRaises(ValueError):
            selected.record(192, key, True, True)
        row = selected.counts[135, "cpp"]
        self.assertEqual((row["unknown"], row["negativeRetained"], row["correctNegative"]), (1, 1, 0))

    def test_measurements_compare_the_same_outputs(self):
        reports = list(PUBLISHED.glob("timing-scopecost-*.json"))
        self.assertEqual(len(reports), 4)
        for path in reports:
            trial = json.loads(path.read_bytes())
            self.assertEqual(benchmark.stats(trial["samples"]), trial["stats"])

    def test_equivalent_replays_require_all_original_files(self):
        actual = json.loads((PUBLISHED / "unchanged18.json").read_bytes())
        status = json.loads((PUBLISHED / "summary.json").read_bytes())
        first = json.loads((PUBLISHED / "call-site-before.json").read_bytes())
        final = json.loads((PUBLISHED / "call-site-after.json").read_bytes())
        self.assertEqual(actual["after"], first["engine"])
        self.assertEqual(final["engine"], status["engineSha256"])
        self.assertEqual(len(first["items"]), 4)
        for original, fixed in zip(first["items"], final["items"], strict=True):
            for key in ("file", "source", "expected"):
                self.assertEqual(original[key], fixed[key])
            self.assertTrue(original["answer"]["facts"]["argument_origins"]["complete"])
            self.assertEqual(fixed["answer"]["facts"]["argument_origins"]["complete"], fixed["expected"])
            self.assertEqual(fixed["answer"]["facts"]["control"]["reachable"], fixed["expected"])
        self.assertEqual(actual["evidence"]["portable"], status["evidence"])
        self.assertEqual({k: len(v) for k, v in actual["evidence"].items()},
                         dict(proof=18, advanced=31, contextual=23, lexical=30, structural=32, portable=6))
        self.assertEqual(actual["files"], 140)
        with TemporaryDirectory() as tmp:
            a, b = Path(tmp)/"a", Path(tmp)/"b"
            for d in (a, b):
                (d/"syntax").mkdir(parents=True)
                (d/"syntax/a.yml").write_bytes(b"sample")
                meta = dict(engineSha256=d.name, evidence={"syntax/a.yml": sha256(b"sample").hexdigest()})
                (d/"summary.json").write_text(json.dumps(meta), encoding="utf-8")
            self.assertEqual(equivalent.compare([a]*6, [b]*6)["files"], 6)
            with self.assertRaisesRegex(ValueError, "distinct"):
                equivalent.compare([a]*6, [a]*6)
            (a/"syntax/a.yml").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "changed"):
                equivalent.compare([a]*6, [b]*6)
            meta["evidence"] = {"../b/syntax/a.yml": sha256(b"sample").hexdigest()}
            (a/"summary.json").write_text(json.dumps(meta), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unexpected evidence name"):
                equivalent.compare([a]*6, [b]*6)
