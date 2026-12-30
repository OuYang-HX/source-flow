"""The independent lint projection can be checked without any upstream source."""
import tempfile
from pathlib import Path
import unittest

from evaluation.quality.public_call_binding import _calls, _diagnostics, _read, evaluate, grade


class PublicCallBindingProjection(unittest.TestCase):
    def test_position_and_form_inventory(self):
        source = "# 色\nrender(plot(1), key=2)\nchart.draw()\n".encode()
        calls, recovery = _calls(source)
        self.assertFalse(recovery)
        self.assertEqual([c["form"] for c in calls], ["identifier", "identifier", "attribute"])
        self.assertEqual(calls[1]["coordinates"], [2, 7, 2, 14])
        self.assertEqual(source[slice(*calls[1]["span"])], b"plot(1)")
        self.assertEqual(list(_diagnostics(b"other:2:7:2:14::note:HIGH\n"))[0]["coordinates"],
                         calls[1]["coordinates"])
        self.assertIsNone(list(_diagnostics(b"unknown-format\n"))[0]["coordinates"])

    def test_two_diagnostics_at_one_position_and_an_unlabelled_call(self):
        raw = b"plot(2)\nplot(3)\n"
        sites, recovery = _calls(raw)
        labels = [dict(site=0, rule="missing-kwoa"), dict(site=0, rule="too-many-function-args"),
                  dict(site=None, rule="unexpected-keyword-arg"), dict(site=1, rule="other")]
        data = dict(files=[dict(path="mini", diagnostics=labels, sites=sites, recovery=recovery)])

        def query(file, source, ranges, fact):
            self.assertEqual(len(ranges), 2)
            return [dict(complete=True, contract="incompatible", assumptions=["ordinary evaluation"],
                         issues=["missingRequired", "tooManyPositional"],
                         parameters=[dict(kind="keyword-only", binding="missing")]),
                    dict(complete=False, contract="unknown")]

        counts = evaluate(data, [raw], "call_binding", query)["counts"]
        self.assertEqual(counts["label/conditional"], 2)
        self.assertEqual(counts["label/unaligned"], 1)
        self.assertEqual(counts["label/other-rule"], 1)
        self.assertEqual(counts["call/labelled/incompatible"], 1)
        self.assertEqual(counts["call/unlabelled/unknown"], 1)

    def test_coarse_missing_is_not_a_keyword_only_proof(self):
        row = dict(complete=True, contract="incompatible", issues=["missingRequired"],
                   parameters=[dict(kind="positional-only", binding="missing")])
        self.assertEqual(grade("missing-kwoa", row, "arity"), "coarse-missing")
        self.assertEqual(grade("missing-kwoa", row, "call_binding"), "different-rejection")
        self.assertEqual(grade("unexpected-keyword-arg", dict(complete=True, contract="compatible"),
                               "call_binding"), "opposite")

    def test_wrong_blob_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "expected.txt"
            file.write_bytes(b"untagged\n")
            with self.assertRaisesRegex(ValueError, "fixture changed"):
                _read(file, "0" * 40)
