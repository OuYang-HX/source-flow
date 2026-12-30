"""Small inert text only. No public fixture or timing dependency."""
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.quality import number_probe as probe


class NumberProbeTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.binary = os.environ.get("AST_GREP", "ast-grep")
        files, cases = [], []
        for name, split, text in (("b.js", "held", "3 | 4; 9;"), ("a.js", "calibration", "5 | 2; 6 | 1;")):
            raw = text.encode()
            (self.root / name).write_bytes(raw)
            files.append(dict(file=name, split=split, sha256=sha256(raw).hexdigest(), source=text,
                              accepted=2, candidates=2, excluded={}))
            for start, end in ((7, len(raw) - 1), (0, 5)):
                cases.append(dict(file=name, start=start, end=end, expected=9 if end == 8 else 7, split=split))
        manifest = "".join(f"{f['sha256']}  {f['file']}\n" for f in reversed(files))
        self.data = dict(files=files, cases=cases, manifest_sha256=sha256(manifest.encode()).hexdigest(),
                         labels_sha256=sha256(probe._json(cases)).hexdigest())
        config = patch.multiple(probe, FILE_COUNT=2, MANIFEST=self.data["manifest_sha256"],
                                LABELS=self.data["labels_sha256"])
        config.start()
        self.addCleanup(config.stop)
        if not os.environ.get("AST_GREP"):
            anchors = {"a.js": [(0, 5), (7, 12)], "b.js": [(0, 5)]}
            stub = patch.object(probe, "locate", return_value=anchors)
            stub.start()
            self.addCleanup(stub.stop)
        self.packet = json.loads(json.dumps(probe._capture(self.binary, self.root, self.data)))

    def test_replay(self):
        legacy = probe._capture(self.binary, self.root, self.data, baseline=True)
        self.assertEqual(probe.legacy(self.packet), legacy)
        self.assertNotIn("3 | 4", json.dumps(self.packet))
        result = probe.score(self.packet)
        self.assertEqual(result["totals"]["cases"], 4)
        self.assertEqual(result["totals"]["before"]["unlocated"], 1)
        self.assertEqual(result["totals"]["before"]["exact"], 3)
        self.assertEqual(result["fallback"]["totals"]["after"]["exact"], 3)

    def test_errors_and_selection(self):
        self.packet["answers"]["3"][0] = dict(reason="invalid_source", diagnostics=["parse"], answer=None)
        result = probe.score(self.packet)
        self.assertEqual(result["errors"]["before"], {"invalid_source": 1})
        self.assertEqual(result["totals"]["before"]["unresolved"], 1)
        jobs, expected, groups = probe.workload(self.packet)
        self.assertEqual([(j["file"], j["start"]) for j in jobs], [("a.js", 0), ("b.js", 0)])
        self.assertTrue(all("sha256" in j and "source" not in j for j in jobs))
        self.assertEqual(expected["before"]["a.js"]["reason"], "invalid_source")
        self.assertEqual(groups, {"calibration": ["a.js"], "held": ["b.js"]})
        self.assertEqual(probe.workload(self.packet, self.root)[0][0]["source"], "5 | 2; 6 | 1;")
        (self.root / "a.js").write_bytes(b"9")
        with self.assertRaises(ValueError):
            probe.workload(self.packet, self.root)

    def test_tampering(self):
        for edit in (lambda p: p["cases"][0].update(expected=0), lambda p: p["cases"].pop(),
                     lambda p: p["files"][0].update(candidates=3),
                     lambda p: p["answers"].pop("1"), lambda p: p["points"]["b.js"].clear(),
                     lambda p: p["answers"]["1"][0]["answer"]["facts"]["number_bits"].update(value=True),
                     lambda p: p["answers"]["1"][0].update(answer=None)):
            packet = json.loads(json.dumps(self.packet))
            edit(packet)
            with self.assertRaises(ValueError):
                probe.score(packet)


if __name__ == "__main__":
    unittest.main()
