"""Replay pure predicate comparisons on a separate small, hand-written panel."""
from copy import deepcopy
from hashlib import sha256
from unittest import TestCase

from evaluation.quality import umber_probe as study


def boards():
    cases = []
    prefixes = {"expression": "boolean m(){ return ", "guard": "void m(){ if (",
                "assertion": "void m(){ assert "}
    for category, prefix in prefixes.items():
        for expr, exact in (("1<2", "always-true"), ('"蓝".length()==2', "always-false"),
                            ("blend()", "unknown")):
            name = "S" + str(len(cases))
            start = "class " + name + " { " + prefix
            code = start + expr + {"expression": ";", "guard": ") {}", "assertion": ' : "hue";'}[category]
            cases.append(dict(id=name, file=name + ".java", language="java", source=code+" }}",
                              start=len(start.encode()), end=len((start+expr).encode()), family=category,
                              group="protection" if exact == "unknown" else "regular", expected=exact,
                              split="calibration"))
    return cases


def packet(cases):
    return dict(points=study._points(cases),
                answers={c["id"]: study.palette_probe._execute(c, study._queries(c["file"],
                              c["start"], c["end"], False)) for c in cases})


class UmberProbe(TestCase):
    def test_term_shapes_and_legacy(self):
        c = boards()
        p = packet(c)
        self.assertTrue(all(study._hit(r, p["points"]) for r in c))
        grades = study._primary(c, p)
        self.assertEqual(grades["all"]["after"],
                         dict(exact=6, unknown=0, wrong=0, missed=0, refused=3, guardFailures=0))
        self.assertEqual(grades["all"]["before"]["unknown"], 6)
        for group in study.KINDS:
            self.assertEqual(grades[group]["after"]["exact"], 2)
        prior = study.legacy(p)
        self.assertTrue(all(len(v) == 1 for v in prior["answers"].values()))
        self.assertEqual(len(study._queries("X.java", 1, 2, True)), 1)

    def test_not_a_reachability_decision(self):
        for state in ("exclude", "retain", "unknown"):
            for truth in ("always-true", "always-false", "unknown"):
                remove = (state == "unknown" and truth == "always-true")
                self.assertEqual(study._review(state, truth), "exclude" if remove else state)

    def test_lost_and_wrong_independent(self):
        items = boards()
        p = packet(items)
        key = items[0]["id"]
        bad = deepcopy(p)
        bad["answers"].pop(key)
        with self.assertRaisesRegex(ValueError, "missing"):
            study._primary(items, bad)
        bad["points"][key] = []
        self.assertEqual(study._primary(items, bad)["all"]["after"]["missed"], 1)
        items[0]["expected"] = "always-false"
        self.assertEqual(study._primary(items, p)["all"]["after"]["wrong"], 1)

    def test_text_hash_for_offline_timing(self):
        job = dict(id="paint", file="A.java", start=0, end=4, sha256=sha256(b"true").hexdigest())
        b = study.TIMER.header([job], "a"*64)
        self.assertEqual(b, study.TIMER.header([dict(job, source="true")], "a"*64))
        with self.assertRaises(ValueError):
            study.TIMER.header([dict(job, source="test")], "a"*64)
