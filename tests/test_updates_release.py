"""Audit the frozen 0.35 records without scanning or executing the fixtures."""
import unittest

from evaluation.quality import logic, scaling, updates

ROOT = updates.ROOT
RECEIPT = "ad808a8f147c59e81fdb6fd08820d767ed0c3bf2f43dfe0e3448cc4c3df6970b"


def read(name):
    return scaling.read(ROOT / (name + ".json"))


class UpdatesRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read("verification35")

    def test_release_receipt(self):
        self.assertEqual(scaling.digest(ROOT / "verification35.json"), RECEIPT)
        stage = self.receipt["stage"]
        self.assertEqual(stage["currentEngineSha256"], updates.ENGINE)
        self.assertEqual((stage["success"], stage["testsRun"], stage["skipped"]), (True, 2720, 0))
        self.assertEqual([p["os"] for p in stage["platforms"]], ["Linux", "Linux", "Windows"])
        self.assertEqual(len(self.receipt["experiments"]), 38)
        for name, checksum in self.receipt["experiments"].items():
            self.assertEqual(scaling.digest(scaling.HERE.parents[1] / name), checksum, name)

    def test_historical_comparison(self):
        self.assertEqual(scaling.digest(ROOT / "direct35.json"),
                         self.receipt["matchingHashes"]["direct35-editengine"])
        diff = read("direct35")
        self.assertEqual((diff["before"], diff["after"]), (logic.ENGINE, updates.ENGINE))
        self.assertEqual(diff["files"], 322)
        self.assertEqual(sum(map(len, diff["evidence"].values())), 322)
        self.assertFalse(any(r["changes"] for r in diff["calls"].values()))
        self.assertFalse(any(r["changed"] for r in diff["sites"].values()))

    def test_default_and_extra_costs(self):
        packets = [read("pr35-" + suffix) for suffix in "abcdefgh"]
        self.assertEqual(scaling.benchmark_times(packets), self.receipt["pr"])
        rows = read("dispatch-times")
        self.assertEqual(updates.cost_summary(rows), read("observations")["costs"])
        with self.assertRaises(ValueError):
            updates.cost_summary(rows[1:])
        rows[3]["arms"]["receiver_constraints"][1][1] = 0
        with self.assertRaises(ValueError):
            updates.cost_summary(rows)

    def test_registered_replay(self):
        summary = read("summary")
        self.assertEqual(summary["engineSha256"], updates.ENGINE)
        self.assertEqual(summary["evidence"],
                         {"observations.json": scaling.digest(ROOT / "observations.json")})
        expected = read("observations")
        self.assertEqual(expected, summary["panels"])
        self.assertEqual(updates.verify(), expected)
        raw = expected["dispatch"]
        for fact, n in zip(updates.FACTS, (0, 72), strict=True):
            finite = raw[fact]["finite"]
            self.assertEqual((finite["total"], finite["stableJoint"], finite["unknown"]),
                             (76, n, 76 - n))
            self.assertEqual([raw[fact][k]["unknown"] for k in ("open", "incomplete")], [4, 4])
            self.assertEqual(raw[fact]["limit"]["total"], 4)
            self.assertFalse(any(x["unstable"] for x in raw[fact].values()))
        self.assertEqual(raw[updates.FACTS[1]]["limit"]["assertion_ungraded"], 4)
        variants = expected["variants"]
        self.assertEqual(variants["forward"], variants["reverse"])
        self.assertEqual(variants["orderChanges"], 0)
        self.assertEqual([variants["forward"][k] for k in ("samples", "before", "passed", "identical")],
                         [130, 118, 130, 118])

    def test_edits(self):
        data = read("observations")["edits"]
        self.assertEqual(len(data["differences"]), 6)
        for row in data["differences"]:
            for kind in ("quality", "queries", "incomplete"):
                self.assertEqual(row[kind], dict(count=0, positions=[]))
        for name, run in data["runs"].items():
            self.assertEqual((run["comparisons"], run["pairs"]), (286, 1584))
            self.assertEqual([g["incomplete"] for g in run["groups"]], [36] * 6)
            if name != "baseline":
                self.assertEqual([g["reused"] for g in run["groups"]], [0, 0, 11, 0, 11, 0])
