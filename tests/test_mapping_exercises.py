"""Offline tests of the paper inventory and its failure paths."""

from __future__ import annotations

from copy import deepcopy
from unittest import TestCase

from evaluation.quality import mapping_exercises as panel


def _reply(q, y):
    from evaluation.quality.mapping_cases import LANG

    fact = deepcopy(y["expect"])
    if fact is None:
        fact = dict(
            complete=False,
            reasons=["excluded"],
            shape=None,
            parameter=None,
            expression=None,
            fields=[],
            missing=[],
            witness=None,
            comparison="unknown",
            assumptions=[],
        )
    else:
        fact["assumptions"] = ["closed independent axes", "Python", "ECMAScript", "TypeScript"]
    fact.update(kind="field-mapping", work=11, **q["site"])
    return dict(
        file=q["file"], language=LANG[q["file"].split(".")[-1]], **q["site"], facts={q["fact"]: fact}
    )


def _batch():
    questions, labels = panel.freeze()
    hits = {k: sites for k, (_, _, sites) in panel.population(questions).items()}
    return {q["id"]: _reply(q, y) for q, y in zip(questions, labels, strict=True)}, hits


class MappingExercisesTests(TestCase):
    def test_split(self):
        data = panel.manifest()
        self.assertEqual(
            [data[k] for k in ("count", "files", "positive", "negative", "guards", "structural")],
            [159, 139, 36, 44, 63, 16],
        )
        self.assertEqual(data["roles"], dict(value=80, unsupported=63, shape=16))
        self.assertEqual(set(data["contracts"]), {"1474"})

    def test_lexical_sites(self):
        for q, y in zip(*panel.freeze(), strict=True):
            paper = y["expect"]
            if not paper:
                continue
            raw = q["source"].encode()

            def text(loc):
                start, end = loc["byteOffset"]["start"], loc["byteOffset"]["end"]
                self.assertTrue(0 < start < end < len(raw))
                self.assertEqual(loc["line"], raw[:start].count(b"\n") + 1)
                return raw[start:end].decode()

            self.assertTrue(text(q["site"]).startswith(("def ", "function ")))
            self.assertEqual(text(paper["parameter"]), "tile")
            roles = q["contract"]["fields"]
            for item in paper["fields"]:
                origin = text(item["origin"])
                if item["source"] is not None:
                    key = roles[item["source"]]["source"]
                    self.assertTrue(origin.endswith(("." + key, '["' + key + '"]')))
                else:
                    self.assertEqual(str(item["constant"]), origin)
                token = "tile" if item["source"] is not None else origin
                for via in item["via"]:
                    self.assertTrue(text(via["value"]).startswith(token))
                    token = text(via["declaration"])
                self.assertTrue(text(item["value"]).startswith(token))
                if item["target"] is not None:
                    expected = roles[item["target"]]["target"]
                    if item["key"]:
                        self.assertEqual(text(item["key"]).strip('"'), expected)
                    else:
                        self.assertEqual(item["index"], expected)

    def test_direction_witness(self):
        for q, y in zip(*panel.freeze(), strict=True):
            if y["role"] != "value":
                continue
            paper = y["expect"]
            witness = paper["witness"]
            self.assertIs(bool(witness), y["changed"])
            if witness is None:
                self.assertTrue(
                    all(p["preservation"] in {"same-role", "equal-values"} for p in paper["fields"])
                )
                continue
            point = witness["inputs"]
            for val, row in zip(point, q["contract"]["fields"], strict=True):
                lo, hi = row["range"]
                self.assertTrue(lo <= val <= hi)
            entry = paper["fields"][witness["field"]]
            expected = point[entry["target"]]
            got = entry["constant"] if entry["source"] is None else point[entry["source"]]
            self.assertNotEqual(expected, got)
            self.assertEqual([witness["expected"], witness["actual"]], [expected, got])

    def test_synthetic_scores(self):
        cells, report = panel.tally(*_batch())
        self.assertEqual(report["grades"], dict(conditional=80, shape=16, abstained=63))
        self.assertEqual(len(cells), 4)
        for cell in cells:
            self.assertEqual(
                [cell[k] for k in ("positive", "negative", "negativeRetained", "positiveMissed")],
                [9, 11, 11, 0],
            )

    def test_unknown_does_not_qualify(self):
        results, hits = _batch()
        q, y = next(zip(*panel.freeze(), strict=True))
        results[q["id"]] = _reply(q, dict(y, expect=None))
        cells, report = panel.tally(results, hits)
        self.assertEqual(report["grades"]["unknown"], 1)
        self.assertEqual(len(cells), 3)
        self.assertIsNone(report["rows"][0]["actual"])
        results[q["id"]]["facts"][q["fact"]]["witness"] = {}
        self.assertEqual(panel.grade(q, y, results[q["id"]])["category"], "wrong-proof")

    def test_evidence_failures(self):
        q, y = next((q, y) for q, y in zip(*panel.freeze(), strict=True) if y["changed"] is True)
        for change in (
            lambda f: f["witness"].update(inputs=[]),
            lambda f: f["fields"][0]["origin"].update(line=0),
            lambda f: f["fields"][0].update(index=False),
            lambda f: f.update(assumptions=[]),
            lambda f: f.update(work=8193),
        ):
            result = _reply(q, y)
            change(result["facts"][q["fact"]])
            self.assertEqual(panel.grade(q, y, result)["category"], "wrong-proof")
        result = _reply(q, y)
        result["facts"][q["fact"]].update(comparison="equivalent")
        self.assertEqual(panel.grade(q, y, result)["category"], "wrong-direction")

    def test_missing_position(self):
        results, hits = _batch()
        hits[next(iter(hits))] = []
        cells, report = panel.tally(results, hits)
        self.assertEqual(len(cells), 3)
        self.assertEqual(report["transport"]["totals"]["complete"], 138)
        self.assertEqual(report["grades"]["missing-position"], 1)
        results.pop(next(iter(results)))
        with self.assertRaises(ValueError):
            panel.tally(results, hits)
