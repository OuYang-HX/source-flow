"""Synthetic placement and scoring tests. Optional pinned static fixture, no JS runtime."""
from collections import Counter
import os
from pathlib import Path
import unittest

from evaluation.quality import public_js_writes as protocol


SITE = dict(span=[9, 12], line=1, column=10)


def _answer(fact, status="never"):
    loc = {"start": 9, "end": 12}
    definition = dict(id=4, byteOffset=loc.copy())
    evidence = dict(firstUses=[1] if status != "never" else [], stops=[{"kind": "exit"}] if status != "must" else [])
    row = dict(status=status, complete=True, reasons=[])
    if fact == "obligations":
        definition.update(status=status, reasons=[], **evidence)
        row.update(definitions=[definition], selectedDefinitions=[4])
    else:
        row.update(definition=definition, **evidence)
    return dict(file=protocol.FILE, language="javascript", line=1, byteOffset=loc, facts={fact: row})


class PinnedWrites(unittest.TestCase):
    def test_sources_require_exact_hash(self):
        with self.assertRaises(ValueError):
            protocol.freeze(b"", b"")
        with self.assertRaises(ValueError):
            protocol.predict([], object)
        with self.assertRaises(ValueError):
            protocol.score([], [], {"inputs": "other"})

    def test_js_columns_and_alignment(self):
        data = "横\n🙂画".encode()
        self.assertEqual(protocol._coordinate(data, len(data)), (2, 4))
        self.assertEqual(protocol._align([SITE], [(1, 10), (1, 9)])[0]["site"], 0)
        self.assertIsNone(protocol._align([SITE], [(1, 9)])[0]["site"])
        self.assertIsNone(protocol._align([SITE, SITE], [(1, 10)])[0]["site"])

    def test_complete_unique_and_aligned(self):
        for fact in protocol.FACTS:
            for status in ("never", "may", "must"):
                reply = _answer(fact, status)
                self.assertEqual(protocol.project(reply, SITE, fact), (status, []))
            reply = _answer(fact)
            row = reply["facts"][fact]
            row["assumptions"] = ["test condition"]
            self.assertEqual(protocol.project(reply, SITE, fact), ("never", ["test condition"]))
            reply["byteOffset"]["start"] -= 1
            self.assertEqual(protocol.project(reply, SITE, fact)[0], "misplaced")
            reply["byteOffset"]["start"] += 1
            definition = row["definitions"][0] if fact == "obligations" else row["definition"]
            definition["byteOffset"]["end"] += 1
            self.assertEqual(protocol.project(reply, SITE, fact)[0], "misplaced-definition")
        reply = _answer("obligations")
        reply["facts"]["obligations"]["selectedDefinitions"].append(7)
        self.assertEqual(protocol.project(reply, SITE, "obligations")[0], "ambiguous")

    def test_unknown_and_incomplete_evidence(self):
        reply = _answer("uses")
        row = reply["facts"]["uses"]
        row["stops"] = []
        self.assertEqual(protocol.project(reply, SITE, "uses")[0], "inconsistent-evidence")
        row["complete"] = False
        self.assertEqual(protocol.project(reply, SITE, "uses")[0], "incomplete")
        row["status"] = "unknown"
        self.assertEqual(protocol.project(reply, SITE, "uses")[0], "unknown")
        self.assertEqual(protocol.project(reply, SITE, "obligations")[0], "absent")
        self.assertEqual(protocol.project({"exception": "Test"}, SITE, "uses")[0], "exception")

    def test_scene_and_position_denominators(self):
        def row(i, marked, status, assumptions=(), boundary=None):
            return dict(id=i, expected=marked, status=status, assumptions=list(assumptions), boundary=boundary)

        rows = [
            row(1, True, "unknown"), row(1, False, "never"), row(2, False, "unknown"),
            row(3, True, "never", ("extra condition",)), row(3, True, "may"),
            row(4, False, "never", boundary="export"), row(5, False, "must"),
            row(6, True, "never"), row(6, True, "unaligned-label"),
        ]
        totals = protocol._totals(rows)
        positions = totals["raw"]["positions"]
        self.assertEqual((positions["tp"], positions["fp"], positions["fn"]), (1, 2, 4))
        self.assertEqual((positions["missOpen"], positions["missRead"]), (3, 1))
        self.assertEqual((positions["silentOpen"], positions["silentRead"]), (1, 1))
        scenes = totals["raw"]["scenes"]
        self.assertEqual((scenes["anyTP"], scenes["alignedTP"], scenes["offTargetOnly"]), (2, 1, 1))
        self.assertEqual((scenes["fp"], scenes["extraInLabelled"], scenes["alignedFN"]), (1, 1, 2))
        self.assertEqual(totals["comparable"]["positions"]["targets"], 8)
        self.assertEqual(totals["rawIncludingConditions"]["positions"]["tp"], 2)
        self.assertEqual(totals["comparableIncludingConditions"]["scenes"]["fp"], 0)

    @unittest.skipUnless(os.environ.get("SOURCE_FLOW_ESLINT_WRITES"), "private pinned fixture directory")
    def test_optional_frozen_source_and_mocked_api(self):
        root = Path(os.environ["SOURCE_FLOW_ESLINT_WRITES"])
        inputs, labels = protocol.freeze((root / "no-useless-assignment.js").read_bytes(),
                                         (root / "LICENSE").read_bytes())
        report = protocol.summary(inputs, labels)
        self.assertEqual((report["inputs"], report["labels"]), (protocol.INPUTS, protocol.LABELS))
        self.assertEqual(report["cases"], {"valid": 52, "invalid": 33})
        self.assertEqual((report["distinct"], report["diagnostics"], report["unaligned"]), (85, 44, 0))
        self.assertEqual(sum(report["targets"].values()), 231)
        self.assertEqual(report["boundaries"]["comparable"], 194)
        self.assertEqual(report["skipped"], {"property": 2, "no-initializer": 7})
        for label in labels:
            self.assertTrue(all(label["boundaries"][e["site"]] is None for e in label["errors"]))

        calls = Counter()

        class Mock:
            def __init__(self, sources):
                self.sources = sources

            def at(self, file, start, end, *, facts):
                calls[facts] += 1
                if not (file == protocol.FILE and 0 <= start < end <= len(self.sources[file].encode())):
                    raise ValueError("bad position")
                raise LookupError("no model")

        answers = protocol.predict(inputs, Mock)
        self.assertEqual(calls, {name: 231 for name in protocol.FACTS})
        self.assertTrue(all(item["answer"] == {"exception": "LookupError"} for item in answers["rows"]))
        totals = protocol.score(inputs, labels, answers)["totals"]
        for name in protocol.FACTS:
            self.assertEqual(totals[name]["raw"]["positions"]["fn"], 44)
            self.assertEqual(totals[name]["raw"]["scenes"]["silentOpen"], 52)
        answers["rows"].reverse()
        with self.assertRaises(ValueError):
            protocol.score(inputs, labels, answers)
