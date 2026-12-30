"""The counting oracle uses only counters on synthetic student scorecards."""

from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
import tempfile
import unittest

from evaluation.quality import queue_profile as qp


def _enumerate(sizes, k, total):
    # Assign every possible set of k blue tokens to rows of scorecard boxes.
    minima = dict(any=total, all=total, sites=total)
    maxima = dict(any=0, all=0, sites=0)
    for blue in combinations(range(total), k):
        tallies = []
        index = 0
        for size in sizes:
            tallies.append(sum(i in blue for i in range(index, index + size)))
            index += size
        counts = dict(
            any=sum(bool(n) for n in tallies),
            all=sum(n == s for n, s in zip(tallies, sizes)),
            sites=sum(tallies),
        )
        for key, v in counts.items():
            minima[key] = min(minima[key], v)
            maxima[key] = max(maxima[key], v)
    return {key: dict(lower=minima[key], upper=maxima[key]) for key in minima}


class CapacityTest(unittest.TestCase):
    def test_extrema_are_attainable(self):
        for length in range(4):
            for sizes in product((1, 2, 3), repeat=length):
                for outside in range(3):
                    total = sum(sizes) + outside
                    if total > 8:
                        continue
                    for k in range(total + 1):
                        self.assertEqual(
                            qp.capacity_bounds(iter(sizes), k, total),
                            _enumerate(sizes, k, total),
                            (sizes, k, total),
                        )

    def test_mixed_card_does_not_identify_student(self):
        record = qp.Record({"keep:blue": 2, "keep:gold": 2}, ((1, 1, 1),), ((2, 2, 1), (1, 1, 1)))
        r = qp.summarize([record])
        blue = r["reasons"]["blue"]["negative"]
        self.assertEqual(blue["any"], dict(lower=1, upper=2))
        self.assertEqual(blue["all"], dict(lower=0, upper=1))
        self.assertEqual(blue["sites"], dict(lower=1, upper=2))
        self.assertEqual(blue["inPureRecords"], 0)
        self.assertEqual(r["scenarios"]["negative"]["pointTransitions"], {"2->1": 1})

    def test_group_is_recomputed_from_the_union(self):
        card = qp.Record({"keep:cast-range": 1, "keep:result-range": 1}, (), ((2, 2, 2),))
        r = qp.summarize([card])
        self.assertEqual(r["groups"]["arithmetic"]["negative"]["all"], dict(lower=1, upper=1))
        self.assertEqual(r["groups"]["arithmetic"]["negative"]["inPureRecords"], 1)
        for reason in ("result-range", "cast-range"):
            self.assertEqual(r["reasons"][reason]["negative"]["all"]["upper"], 0)

    def test_sums_preserve_record_boundaries(self):
        a = qp.Record({"keep:blue": 2}, (), ((1, 1, 0), (1, 1, 1)))
        b = qp.Record({"keep:gold": 2}, ((2, 2, 0),), ())
        r = qp.summarize([a, b])
        self.assertEqual(r["reasons"]["blue"]["positive"]["sites"]["upper"], 0)
        self.assertEqual(r["reasons"]["blue"]["negative"]["all"]["lower"], 2)
        self.assertEqual(r["scenarios"]["positive"]["counts"]["lostByPoint"], 1)
        self.assertEqual(r["pointComparison"]["negativeLossesInThoseRecords"], 0)
        self.assertEqual(r["pointComparison"]["recordsWithMatchingProtectionCount"], 0)

    def test_invalid_capacities_and_actions(self):
        for args in (
            ([True], 1, 1),
            ([0], 0, 0),
            ([-1], 0, 1),
            ([2], 1, 1),
            ([], 3, 2),
            ([], False, 1),
            ([], 1, -1),
        ):
            with self.assertRaises(ValueError):
                qp.capacity_bounds(*args)
        for actions, triple in (
            ({"keep:blue": 1}, (0, 1, 1)),
            ({"keep:blue": 1}, (1, 1, 2)),
            ({"keep:blue": 1}, (1, 1, False)),
            ({"keep:blue": 1}, (1, 1)),
            ({"keep:blue": 2}, (1, 1, 1)),
            ({"keep:blue": 1}, (2, 1, 1)),
            ({"keep:blue": True}, (1, 1, 1)),
            ({"keep:": 1}, (1, 1, 1)),
            ({"extra:gold": 1}, (1, 1, 1)),
        ):
            with self.assertRaises(ValueError):
                qp.summarize([qp.Record(actions, (triple,), ())])


def _archive(root, student="red", extra=False):
    # The adapter reads the archived sign convention. The toy numbers count
    # score boxes on paper, with no program under analysis.
    entries = [
        dict(
            cwe=1,
            profiles={
                "guarded": dict(
                    actions={"keep:blue": 2, "keep:gold": 1, "drop:gray": 1},
                    scenarios={"bad": [1, 1, 1], student: [2, 2, 0], "white": [1, 0, 0]},
                )
            },
        ),
        dict(
            cwe=1,
            profiles={
                "guarded": dict(actions={"keep:orange": 1}, scenarios={"bad": [1, 1, 0], "teal": [0, 0, 0]})
            },
        ),
    ]
    if extra:
        entries.append(dict(cwe=2, profiles={}))
    data = b"".join((json.dumps(e) + "\n").encode() for e in entries)
    (root / "cases.jsonl").write_bytes(data)

    def total(p, n, sites):
        return dict(tp=p, fp=n, tn=3 - n, fn=2 - p, reviews=p + n, sites=sites)

    def section(p, n, sites):
        return dict(
            methods=5, positives=2, negatives=3, baseline=total(2, 2, 5), combined=total(p, n, sites)
        )

    history = dict(
        overall=section(2, 1, 4),
        pointOnly=section(1, 0, 1),
        actions={"keep:blue": 2, "keep:gold": 1, "drop:gray": 1, "keep:orange": 1},
    )
    report = dict(modeled=[1], profiles={"guarded": history}, ledgerSha256=sha256(data).hexdigest())
    (root / "report.json").write_text(json.dumps(report), encoding="utf-8")
    return report


class ArchiveTest(unittest.TestCase):
    def test_deterministic_nonidentifying_accounting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _archive(root)
            a = qp.profile(root)
            _archive(root, "different student", True)
            b = qp.profile(root)
            self.assertEqual(a["summarySha256"], b["summarySha256"])
            self.assertNotEqual(a["source"]["digests"], b["source"]["digests"])
            self.assertNotIn("different student", json.dumps(b))
            self.assertEqual(b["summary"]["records"], 2)
            self.assertEqual(b["summary"]["scenarios"]["negative"]["counts"]["lostByCombined"], 1)
            self.assertEqual(b["summary"]["scenarios"]["negative"]["counts"]["lostByPoint"], 1)
            self.assertEqual(b["summary"]["scenarios"]["positive"]["pointLossBySoleReason"], {"orange": 1})
            output = root / "score.json"
            qp.main([str(root), "--output", str(output)])
            self.assertEqual(json.loads(output.read_bytes()), b)
            with self.assertRaises(FileExistsError):
                qp.main([str(root), "--output", str(output)])

    def test_digest_and_totals_are_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _archive(root)
            path = root / "cases.jsonl"
            path.write_bytes(path.read_bytes().replace(b'"red"', b'"navy"'))
            with self.assertRaisesRegex(ValueError, "digest"):
                qp.profile(root)
            report = _archive(root)
            report["profiles"]["guarded"]["pointOnly"]["combined"]["tp"] = 2
            (root / "report.json").write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "totals"):
                qp.profile(root)
            _archive(root)
            path.write_bytes(path.read_bytes().replace(b'"red"', b'"white"'))
            with self.assertRaisesRegex(ValueError, "duplicate"):
                qp.profile(root)

    def test_optional_pair_must_match_reconstructed_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = _archive(root)
            row = report["profiles"]["guarded"]
            now = row["overall"]["combined"]
            initial = row["overall"]["baseline"]
            point = row["pointOnly"]["combined"]
            # One box removed in the combined column, point-only count unchanged.
            pair = dict(
                candidate=dict(ledgerSha256=report["ledgerSha256"]),
                columns=["case", "cwe", "scenario", "raw", "standard", "candidate", "pointOld", "pointNew"],
                profiles={
                    "guarded": dict(
                        after={"combined": now},
                        before={"combined": initial},
                        direct=[point, point],
                        changes=[[1, 1, "red", 1, 1, 0, 0, 0]],
                    )
                },
            )
            side = root / "paired.json"
            side.write_text(json.dumps(pair), encoding="utf-8")
            self.assertEqual(qp.profile(root)["pairedComparisons"]["paired"]["lostPositive"], 0)
            pair["profiles"]["guarded"]["changes"] = []
            side.write_text(json.dumps(pair), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "paired changes"):
                qp.profile(root)

    def test_trace_cannot_refer_to_another_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _archive(root)
            (root / "trace.json").write_text('{"ledgerSha256":"different"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "different ledger"):
                qp.profile(root)


if __name__ == "__main__":
    unittest.main()
