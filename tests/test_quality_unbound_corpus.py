"""Offline checks with small, independent fixtures. Test input is never imported."""

from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.quality import unbound_corpus as corpus


SOURCE = (b"def layout(wide):\n"
          b"    if wide:\n"
          b"        gap = 4\n"
          b"    return gap  # [possibly-used-before-assignment]\n")
EXPECTED = (b"possibly-used-before-assignment:4:11:4:14:layout:"
            b"Possibly using variable 'gap' before assignment:CONTROL_FLOW\n")


def use(uid, **fields):
    return dict(id=uid, byteOffset=dict(start=5, end=8), **fields)


class UnboundCorpusTests(unittest.TestCase):
    def test_exact_identifier_and_real_reaching_read(self):
        masked, sites = corpus.extract("panel.py", SOURCE, EXPECTED)
        self.assertNotIn(b"assignment", masked)
        self.assertEqual(len(masked), len(SOURCE))
        site, = sites
        start, end = site["span"]
        self.assertEqual(masked[start:end], b"gap")
        result = corpus.evaluate({"panel.py": masked}, sites, "reaching")
        self.assertEqual(result["counts"]["E0606"]["hit"], 1)
        self.assertTrue(result["rows"][0]["uses"][0]["mayBeUnassigned"])

    def test_multiple_inline_labels_offset_crlf_and_utf8_columns(self):
        code = ("# +1: [used-before-assignment, used-before-assignment]\r\n"
                "x = 宽 + b\r\n").encode()
        txt = ("used-before-assignment:2:4:2:7::Using variable '宽' before assignment:HIGH\n"
               "used-before-assignment:2:10:2:11::Using variable 'b' before assignment:HIGH\n")
        masked, sites = corpus.extract("panel.py", code, txt.encode())
        self.assertEqual(masked.count(b"\r\n"), 2)
        self.assertEqual([masked[s:e].decode() for s, e in (r["span"] for r in sites)], ["宽", "b"])
        self.assertEqual([r["expected"] for r in sites], ["E0601", "E0601"])

    def test_controls_skip_write_only_and_other_scopes(self):
        code = (b"def draw(panel):\n"
                b"    x = 1\n"
                b"    x += 2\n"
                b"    panel.x = panel.width\n"
                b"    panel.show(x=x)\n"
                b"    def nested():\n"
                b"        return x\n"
                b"    return x\n")
        _, sites = corpus.extract("panel.py", code, b"")
        self.assertEqual([(r["line"], r["column"]) for r in sites], [(3, 4), (5, 17), (8, 11)])
        self.assertTrue(all(r["expected"] == "silent" for r in sites))

    def test_drift_is_not_silence(self):
        for expected in (b"", EXPECTED * 2, EXPECTED.replace(b":14:", b":13:"),
                         EXPECTED.replace(b"'gap'", b"'other'")):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                corpus.extract("panel.py", SOURCE, expected)
        with patch.object(Path, "read_bytes", return_value=b"edited"), self.assertRaises(ValueError):
            corpus.verified(Path("."))

    def test_only_selected_exact_uses_count(self):
        fact = dict(complete=True, selectedUses=[2], uses=[
            use(1, mayBeUnassigned=True), use(2, mayBeUnassigned=False)])
        observed = corpus.observe(fact, "reaching", [5, 8])
        self.assertEqual(observed["decision"], "clear")
        self.assertEqual([r["id"] for r in observed["uses"]], [2])
        self.assertEqual(corpus.observe(fact, "reaching", [6, 8])["decision"], "unmatched")
        fact["selectedUses"] = [4]
        self.assertEqual(corpus.observe(fact, "reaching", [5, 8])["decision"], "unmatched")
        fact["complete"] = False
        self.assertEqual(corpus.observe(fact, "reaching", [5, 8])["decision"], "unknown")

    def test_incomplete_copy_invalidates_the_whole_read(self):
        fact = dict(complete=True, selectedUses=[0, 1], uses=[
            use(0, status="unassigned", states=["python-unbound"],
                definitelyInitialized=False, definitelyAssigned=False),
            use(1, status="assigned", states=["assigned"],
                definitelyInitialized=True, definitelyAssigned=True)])
        observed = corpus.observe(fact, "initialization", [5, 8])
        self.assertEqual(observed["decision"], "alert")
        self.assertEqual(observed["uses"], fact["uses"])
        fact["uses"][1]["complete"] = False
        self.assertEqual(corpus.observe(fact, "initialization", [5, 8])["decision"], "unknown")

    def test_explicit_misses_extras_and_query_errors_are_separate(self):
        masked, sites = corpus.extract("panel.py", SOURCE, EXPECTED)
        sites += [dict(sites[0], expected="silent"), dict(sites[0], expected="E0601")]
        start, end = sites[0]["span"]

        def answer(flag):
            row = dict(id=0, byteOffset=dict(start=start, end=end), mayBeUnassigned=flag)
            return {"facts": {"reaching": dict(complete=True, selectedUses=[0], uses=[row])}}

        with patch("jstring.Inspector") as inspector:
            inspector.return_value.at.side_effect = [answer(False), answer(True), RuntimeError()]
            report = corpus.evaluate({"panel.py": masked}, sites, "reaching")
        self.assertEqual([row["outcome"] for row in report["rows"]], ["miss", "extra", "error"])
