"""Public arity boundaries. The snippets are inert syntax, never compiled or run."""
from importlib.util import find_spec
import unittest

from evaluation.quality import argument_shape as probes
from jstring import Inspector
from jstring.argument_shape import _numeric


def _fact(actual, ext="js", *, setup="", params=None):
    file = "Tiles." + ext
    hint = "" if ext == "js" else ": number"
    params = "x" + hint if params is None else params
    source = f"// 画格\nfunction tint({params}){{return 1;}}\nfunction panel(){{{setup}return "
    start = len(source.encode())
    source += f"tint({actual})"
    end = len(source.encode())
    view = Inspector({file: source + ";}\n"})
    return probes._query(view, file, dict(start=start, end=end))


class ArgumentShapeTests(unittest.TestCase):
    def test_registered_probes_and_old_outputs(self):
        rows = probes.inventory()["rows"]
        self.assertEqual(len(rows), 168)
        self.assertEqual(sum(r["expected"] is not None for r in rows), 90)
        # All 94 original rows are available even without the optional dialect.
        if find_spec("tree_sitter_arkts") is None:
            old = probes.arity.run("arity", list(probes.arity.cases()))
            self.assertEqual(old["predictionSha256"], probes.PREDICTIONS)
            for r in rows:
                got = probes._observe(r["file"], r["source"], r["span"], r["expected"])[0]
                self.assertIn(got["grade"], {"known", "withheld", "loader-rejected"})
            return
        report = probes.measure()
        self.assertEqual(report["grades"], {"known": 90, "withheld": 46, "loader-rejected": 32})
        self.assertEqual(report["originalPrediction"], probes.PREDICTIONS)
        self.assertEqual(report["originalPublic"], "bd69d8e32970197c4f0eef25957f0139ed16ea4f45e55d5df5cb1c96c6d2c55b")
        self.assertEqual(report["slotsPublic"], "0ebac6c9990c348f23252d199621bebcea3861c0e870b09ca8c5de9ad51f868a")

    def test_lexical_spelling_without_converting_values(self):
        for literal in (b"0", b"0n", b"012", b"09", b"0.0_1", b"09.0_1", b"0e0_2", b"0E-1_2",
                        b"1.2_3", b".1_2", b"1_0e+1_0", b"0xf_en",
                        b"0Xa_1b_0", b"0O1_0n", b"0B1_0n", b"9" * 12000, b"1e" + b"9" * 12000):
            self.assertTrue(_numeric(literal), literal)
        for literal in (b"0_1", b"00_1", b"0_1n", b"00n", b"009n", b"1__2", b"1_.2",
                        b"1._2", b"2e+_2", b"2_e3", b"2e_9", b"0b_1", b"0o_2", b"0x_7", b"3_n"):
            self.assertFalse(_numeric(literal), literal)

    def test_radix_separators_and_bigints(self):
        for lead, digits in (("0x", "fa57"), ("0X", "EA0B"), ("0o", "1075"), ("0b", "1010"), ("", "2004")):
            for i in range(1, len(digits)):
                raw = lead + digits[:i] + "_" + digits[i:]
                for suffix in ("", "n"):
                    literal = raw + suffix
                    self.assertTrue(_numeric(literal.encode()))
                    self.assertEqual(_fact(literal)["arguments"], 1, literal)
            if lead:
                self.assertFalse(_numeric((lead + "_" + digits).encode()))

    def test_elisions_remain_local_to_the_array(self):
        for ext in ("js", "ts"):
            for n in range(1, 7):
                inner = ",/* gap */" * n
                fact = _fact(f"[{inner}], /* end */", ext)
                self.assertEqual((fact["arguments"], fact["contract"]), (1, "compatible"))
                invalid = _fact("1, /* gap */ ,3", ext)
                self.assertFalse(invalid["complete"])
                self.assertEqual((invalid["issues"], invalid["evidence"]), ([], []))
                self.assertTrue(invalid["reasons"])
            literal = _fact("/* paint */ 'x,,y', // after\n [,,2],", ext)
            self.assertTrue(literal["complete"])
            self.assertEqual(literal["arguments"], 2)

    def test_script_context_and_stale_answers(self):
        self.assertEqual(_fact("let", setup="var let = 5;")["arguments"], 1)
        self.assertEqual(_fact("undefined", setup="const undefined = 3;")["arguments"], 1)
        self.assertFalse(_fact("let", setup="const let = 5;")["complete"])
        file = "Paint.js"
        good = "function tint(a,b){return 1;} function page(){return tint(1, 2);}"
        bad = good.replace("(1, 2)", "(1,,2)")
        start = good.rindex("tint(")
        span = dict(start=start, end=start + len("tint(1, 2)"))
        before = Inspector({file: good})
        first = probes._query(before, file, span)
        changed = before.updated({file: bad})
        answer = probes._query(changed, file, span)
        self.assertFalse(answer["complete"])
        self.assertEqual(answer, probes._query(Inspector({file: bad}), file, span))
        self.assertEqual(first, probes._query(before, file, span))
        self.assertEqual(first, probes._query(changed.updated({file: good}), file, span))


if __name__ == "__main__":
    unittest.main()
