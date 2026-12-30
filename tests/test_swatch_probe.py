"""Handmade snapshots for the projection protocol, independent of both cohorts."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.quality import swatch_probe as probe, swatch_sources as sources


def fixture():
    text = "class A { void fold(){ assert Ink.K == 4; } }"
    arrow = "public class Ink { public static final int K=4; public static int paint; }"
    pos = arrow.index("Ink")
    info = dict(file="Ink.java", source=arrow, start=pos, end=pos + 3)
    row = dict(id="case", language="java", family="paper", file="A.java", source=text, start=text.index("assert"),
               end=text.index(";") + 1, providers=[info], parents=[], group="regular",
               truth=dict(enabled=[["passed", 1, False]], disabled=[["skipped", 1, False]]))
    loc = dict(file="A.java", sha256=sha256(text.encode()).hexdigest(),
               declarations=[[text.index("void"), text.index("}")+1]], assertions=[[row["start"], row["end"]]])
    return row, probe._capture({"case": row}, {"case": loc})


class SwatchProbeTests(unittest.TestCase):
    def test_class_selection(self):
        raw = {"q/Ink.java": "package q; public class Ink {public static final int K=3;}",
               "q/P.java": "package q; public class P extends Q {}",
               "q/Q.java": "package q; public class Q {}"}
        index = {("q", Path(k).stem): [k] for k in raw}

        def load(k):
            b = raw[k].encode()
            return sources._header(b), b

        unit = sources._header(b"package p; import q.*; class C extends P { void a(){ assert Ink.K==3; }}")
        providers, parents = sources._choose(unit, index, load)
        self.assertEqual([r["file"] for r in providers], ["q/Ink.java"])
        self.assertEqual([r["file"] for r in parents], ["q/P.java", "q/Q.java"])
        for key in index:
            self.assertEqual(sources._choose(unit, index | {key: index[key] * 2}, load), ([], []))
        del index["q", "Q"]
        self.assertEqual(sources._choose(unit, index, load), ([], []))

    def test_class_evidence(self):
        row, data = fixture()
        self.assertEqual(probe._check_links(data), dict(solvedWithClasses=1, fields=1))
        self.assertEqual(probe.chalk_probe._score([{k: v for k, v in row.items() if k != "parents"}],
                         probe._plain(data), (1, 1))["overall"]["queues"]["after"]["TN"], 1)
        for what in ("provider", "filename", "index"):
            bad = deepcopy(data)
            f = bad["after"]["case"][0]["answer"]["facts"][probe.FINITE]
            if what == "provider":
                f["boundClasses"].clear()
            elif what == "filename":
                entry = next(r for r in f["evidence"] if r["file"] == "Ink.java")
                entry["file"] = "other.java"
            else:
                bad["manifest"]["case"]["providers"][0]["start"] += 1
            with self.subTest(what=what), self.assertRaises(ValueError):
                probe._check_links(bad)

    def test_timings_and_inventory(self):
        row, data = fixture()
        empty = dict(anchors={}, before={}, after={})
        with patch.object(probe, "boards", return_value=[row]):
            jobs, expected, groups = probe.workload(dict(primary=data, public=empty))
        files = {jobs[0]["id"]: probe._files(row, "A.java")}
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cost"
            cost = probe.cost
            cost.measure(path, jobs, files)
            current = cost.engine_digest()
            result = cost.summarize(path, jobs, expected, current, groups)
            self.assertEqual((result["pairs"], result["jobs"]), (24, 1))
            changed = deepcopy(jobs)
            changed[0]["providers"][0]["start"] -= 1
            with self.assertRaises(ValueError):
                cost.summarize(path, changed, expected, current, groups)
            files[jobs[0]["id"]]["Ink.java"] += "\n"
            with self.assertRaises(ValueError):
                cost.verify(jobs, files)
