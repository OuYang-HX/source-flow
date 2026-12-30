"""Replay frozen drawing streams and challenge the grading rules without loading jstring."""
import copy
import json
from pathlib import Path
import unittest

from evaluation.quality import view_scale as v

ROOT = Path(v.__file__).parent / "results" / "view_scale"
PROTOCOL = "1442b196102ffc45c74bb994a7a276e3632664350c0762c4d1183935e54f4513"
ARMS = "e8d5ca4644970a73705db7ed5dd3ba11662ea840b88238a5a573e6fa821f5b13"

MEASUREMENTS = {
    "baseline": "cdf014c902543ef04620b51168debcbac9c464284fc48bd2b79d3276e551baaf",
    "baseline-summary": "3a47596594b3c6505e6546fb9ce0b96e3f9835d3d83d77cd91df860a8d7d3eac",
    "paired": "66085289322ebd23276ba6389587a201d0fa99e086f7b2c76df83e65d3054897",
    "paired-summary": "c266caf75507f06b90c5883d78ef2bab5f43a68539a6c7d860f84e58839cde9d"
}


class DrawingViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = v.load(ROOT / "baseline.json")
        cls.spec = v.load(ROOT / "protocol.json")
        cls.files = v.fixture("sparse100")
        cls.observed = cls.base["observations"]["sparse100"]["base"]
        cls.block = cls.observed["records"]["blocks"][0].replace("src/ui####/", "src/ui0000/")

    def test_registration(self):
        self.assertEqual(v.digest((ROOT / "protocol.json").read_bytes()), PROTOCOL)
        self.assertEqual(v.digest((ROOT / "arms.json").read_bytes()), ARMS)
        arms = v.load(ROOT / "arms.json")
        self.assertEqual(arms["protocol"], PROTOCOL)
        self.assertEqual(arms["policy"], self.spec["policy"])
        self.assertEqual(self.base["engines"], {"base": arms["engines"]["base"]})
        for n in (100, 800, 1200, 3000, 5000):
            a, b = (self.spec["workloads"][f"{k}{n}"] for k in ("sparse", "dense"))
            self.assertEqual(a["sha256"], b["sha256"])
            self.assertEqual((a["files"], a["scanFiles"], a["captures"], a["rounds"]), (n, 1, 4, 24))
            self.assertEqual((b["files"], b["scanFiles"], b["captures"], b["rounds"]), (n, n, 2*n, 6))
        self.assertEqual(self.spec["workloads"]["unicode"]["bytes"], 2590335)

    def test_order_and_statistics(self):
        plan = list(v.plan(True))
        for case in v.CASES:
            trials = [(arm, i) for k, arm, i in plan if k == case and i >= 0]
            count = 6 if case in v.DENSE else 24
            self.assertEqual(len(trials), 2 * count)
            self.assertEqual(sum(arm == "base" for arm, _ in trials[::2]), count // 2)
            for i in range(count):
                self.assertEqual(set(trials[2*i:2*i+2]), {("base", i), ("candidate", i)})
        ns = [i * 1_000_000 for i in range(24, 0, -1)]
        self.assertEqual(v.distribution(ns, False), {"medianMs": 12.5, "p95Ms": 23})
        self.assertEqual(v.distribution(ns[:6], True), {"medianMs": 21.5, "samplesNs": ns[:6]})

    def grade(self, tag, mutate):
        raw = json.loads(self.block.splitlines()[list(v.EXPECTED).index(tag)])
        item = raw["analysis"]
        mutate(item)
        return v.classify(item, raw["file"], tag, raw["metaVariables"]["single"]["WIDTH"]["range"]["byteOffset"],
                          self.files)

    def test_partial_claims_and_failures(self):
        self.assertEqual(self.grade("bounded", lambda a: None)[:4], ("correct", "open", "right", False))
        self.assertEqual(self.grade("bounded", lambda a: a["facts"]["state"].update(value=3))[0], "wrong")
        self.assertEqual(self.grade("fixed", lambda a: a["facts"]["state"].update(value=4.0))[0], "wrong")
        self.assertEqual(self.grade("saved", lambda a: a["facts"]["constraints"]["interval"].update(upper=4))[0],
                         "wrong")
        self.assertEqual(self.grade("mirrored", lambda a: a["facts"].update(
            state={"complete": False, "reasons": ["analysis unit limit exceeded"]}))[0], "unresolved")
        self.assertEqual(self.grade("fixed", lambda a: a.update(error="cannot locate"))[0], "failure")
        self.assertTrue(self.grade("fixed", lambda a: a["facts"]["state"].update(evidence=[]))[3])
        self.assertTrue(self.grade("mirrored", lambda a: a["facts"]["state"]["evidence"][0].update(
            file="src/ui0001/Layout.java"))[3])

    def test_rejects_dropped_reordered_or_altered_rows(self):
        for change in ("drop", "reverse", "metadata", "selection"):
            copy_row = copy.deepcopy(self.observed)
            records = copy_row["records"]
            lines = records["blocks"][0].splitlines(keepends=True)
            if change == "drop":
                lines.pop()
            elif change == "reverse":
                lines.reverse()
            elif change == "metadata":
                lines[0] = lines[0].replace('"severity": "info"', '"severity": "warning"')
            else:
                lines[0] = lines[0].replace('"start": 151', '"start": 150')
            records["blocks"][0] = "".join(lines)
            with self.subTest(change=change), self.assertRaises(ValueError):
                v.replay(copy_row, "sparse100", self.files, self.spec["workloads"]["sparse100"])

    def test_preserves_regressions(self):
        a = ("fixed", "correct", "right", "right", False, ())
        b = ("fixed", "unresolved", "unknown", "unknown", True, ("no proof",))
        changes = v.compare([a, b], [b, a])
        self.assertEqual(changes["fixed.status correct -> unresolved"], 1)
        self.assertEqual(changes["fixed.status unresolved -> correct"], 1)

    def test_public_streams(self):
        arms = v.load(ROOT / "arms.json")
        self.assertEqual(v.load(ROOT / "paired.json")["engines"], arms["engines"])
        v.verify(ROOT, True)
        for name, sha in MEASUREMENTS.items():
            self.assertEqual(v.digest((ROOT / (name + ".json")).read_bytes()), sha, name)

    def test_known_boundaries(self):
        results = v.load(ROOT / "paired-summary.json")
        for case, expected in zip(v.CASES, [4, 4, 2, 2, 2, 2, 200, 1365, 1024, 1024, 1024], strict=True):
            before = results[case]["base"]["groups"]["all"]
            after = results[case]["candidate"]["groups"]["all"]
            self.assertEqual(before["correct"], expected)
            self.assertEqual(before["unresolved"] + expected, after["records"])
            self.assertEqual(after["correct"], after["records"])
            self.assertEqual(after["interval.right"], after["records"])
            self.assertEqual(after["state.open"] * 4, after["records"])
            self.assertEqual(after["state.right"] * 4, after["records"] * 3)
            self.assertEqual(after["evidenceGap"], 0)
        old = results["dense5000"]["base"]
        self.assertEqual(old["groups"]["all"]["limitExceeded"], 7952)
        self.assertEqual(old["reasons"]["unresolved direct call"], 1024)
