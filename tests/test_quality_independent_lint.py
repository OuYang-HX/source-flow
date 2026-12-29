"""Protocol-only checks with original synthetic text and mock diagnostics."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality import independent_lint as lint


PY = """if '雪':  # [using-constant-test]
    pass
if 5 if 8 else 2:  # [using-constant-test]
    pass
if 9:  # [using-constant-test]
    pass
"""
EXPECTED = b"""using-constant-test:1:3:1:8::sample:INFERENCE
using-constant-test:3:8:3:9::sample:INFERENCE
using-constant-test:5:0:6:8::sample:INFERENCE
"""
GO = b"""package sample
func lesson() {
    var grid uint16
    _ = grid << 25 // want "grid .16 bits. too small for shift of 25"
    grid >>= 27 // want "too small for shift"
    _ = grid<<2 | grid>>3
}
"""


def location(site, key="span"):
    a, b = site[key]
    return dict(line=site["line"], byteOffset=dict(start=a, end=b))


def fake(manifest, site, fact, **attrs):
    data = dict(complete=True, reasons=[], **attrs)
    return dict(file=manifest["file"], language=manifest["language"], **location(site),
                facts={fact: data})


class IndependentLint(unittest.TestCase):
    def setUp(self):
        self.py, self.py_sources = lint.inventory("python", PY.encode(), EXPECTED)
        self.py["file"] = "trial.py"
        self.go, self.go_sources = lint.inventory("go", GO)
        self.go["file"] = "trial.go"

    def test_bytes_nested_and_owner_coordinates(self):
        literal, outer, inner, statement = self.py["sites"]
        self.assertEqual(literal["span"], [3, 8])
        self.assertNotIn("label", outer)
        self.assertEqual(inner["label"]["location"], "expression")
        self.assertEqual(inner["span"], inner["label"]["span"])
        self.assertEqual(self.py_sources["masked"][slice(*inner["span"])], b"8")
        self.assertEqual(statement["label"]["location"], "owner")
        self.assertNotEqual(statement["label"]["span"], statement["span"])
        self.assertEqual(self.py_sources["original"], PY.encode())
        self.assertEqual(len(self.py_sources["masked"]), len(PY.encode()))
        self.assertNotIn(b"constant-test", self.py_sources["masked"])

    def test_wrong_or_missing_diagnostic_refused(self):
        for broken in (EXPECTED.replace(b":1:8:", b":1:6:"), b"", EXPECTED + EXPECTED):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                lint.inventory("python", PY.encode(), broken)

    def test_go_same_line_and_compound(self):
        first, second, left, right = self.go["sites"]
        self.assertEqual(first["label"]["count"], 25)
        self.assertEqual(first["label"]["width"], 16)
        self.assertEqual(second["operator"], ">>=")
        self.assertNotIn("width", second["label"])
        self.assertEqual(left["line"], right["line"])
        self.assertNotEqual(left["token"], right["token"])
        self.assertNotIn(b"want", self.go_sources["masked"])
        with self.assertRaises(ValueError):
            lint.inventory("go", GO.replace(b"grid << 25", b"grid << 25 | grid >> 26"))
        with self.assertRaises(ValueError):
            lint.inventory("go", GO.replace(b"too small for shift", b"other"))

    def test_guard_requires_actual_integer_counts_and_position(self):
        site = self.py["sites"][0]
        answer = fake(self.py, site, "guards", **location(site), inputs=1, verdict="always-true",
                      counts=dict(true=1, false=0, excluded=0))
        data = answer["facts"]["guards"]

        def status():
            return lint.project(answer, self.py, site, "guards")

        self.assertEqual(status(), "always-true")
        data["counts"]["true"] = True
        self.assertEqual(status(), "invalid")
        data.update(inputs=2, counts=dict(true=2, false=0, excluded=0))
        self.assertEqual(status(), "invalid")
        data.update(inputs=1, counts=dict(true=0, false=0, excluded=1), verdict="unreachable")
        self.assertEqual(status(), "unreachable")
        data["assumptions"] = ["sample"]
        self.assertEqual(status(), "conditional")
        data["byteOffset"]["end"] += 1
        self.assertEqual(status(), "misplaced")

    def test_state_requires_exact_typed_scalar(self):
        site = self.py["sites"][1]
        cases = [("integer", 0, "falsy"), ("boolean", True, "truthy"), ("integer", True, "unknown"),
                 ("finite", [1, 2], "unknown"), ("float", float("inf"), "unknown")]
        for kind, value, status in cases:
            answer = fake(self.py, site, "state", kind=kind, value=value)
            self.assertEqual(lint.project(answer, self.py, site, "state"), status)
            answer["facts"]["state"]["reasons"] = ["uncertain"]
            self.assertEqual(lint.project(answer, self.py, site, "state"), "unknown")

    def test_go_operator_and_count_must_match(self):
        site = self.go["sites"][0]
        token = dict(file=self.go["file"], role="operator", **location(site, "token"))
        answer = fake(self.go, site, "shifts", operator="<<", atLeastWidth="all", negative="none",
                      behavior=dict(atLeastWidth="defined"), evidence=[token],
                      count=dict(values=[25]), operand=dict(bits=16))
        status = lint.project(answer, self.go, site, "shifts")
        self.assertEqual(status, "wide")
        for values, outcome in [([25], "exact"), ([26], "different"), ([24, 25], "unknown")]:
            answer["facts"]["shifts"]["count"]["values"] = values
            self.assertEqual(lint._numeric(answer, site["label"], status), outcome)
        token["byteOffset"]["end"] -= 1
        self.assertEqual(lint.project(answer, self.go, site, "shifts"), "misplaced")

    def test_silent_unknown_and_different_control_never_pool(self):
        original = [
            dict(span=s["span"], result=fake(self.go, s, "shifts")) for s in self.go["sites"]
        ]
        for item in original:
            item["result"]["facts"]["shifts"]["complete"] = False
        control = deepcopy(original)
        control[-1]["result"] = dict(exception="sample")
        run = dict(manifest=sha256(lint.encode(self.go)).hexdigest(),
                   predictions=dict(original=dict(shifts=original), masked=dict(shifts=control)))
        report = lint.score(self.go, run)
        self.assertEqual(report["changes"]["shifts"]["status"], [control[-1]["span"]])
        self.assertEqual(len(report["details"]), 4)
        self.assertEqual(report["summary"]["shifts"]["original"]["status/silent/binary"], {"unknown": 2})
        control.reverse()
        with self.assertRaises(ValueError):
            lint.score(self.go, run)
        control.reverse()
        control.pop()
        with self.assertRaises(ValueError):
            lint.score(self.go, run)

    def test_wrong_upstream_refused_before_prediction(self):
        with TemporaryDirectory(dir=".") as folder:
            Path(folder, "a.go").write_bytes(GO)
            Path(folder, "LICENSE").write_text("sample")
            with self.assertRaisesRegex(ValueError, "upstream"):
                lint.freeze("go", Path(folder))

    def test_public_path_synthetic_only(self):
        for manifest, sources in [(self.go, self.go_sources), (self.py, self.py_sources)]:
            run = lint.predict(manifest, sources)
            report = lint.score(manifest, run)
            self.assertEqual(len(report["details"]), len(manifest["sites"]) * len(manifest["facts"]))
            for row in report["details"]:
                for mode in lint.VERSIONS:
                    self.assertNotIn(row[mode]["status"], {"exception", "misplaced", "invalid"})
