"""Generated labels and mock public responses only. No external files needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.quality.public_python_bindings import (
    FILE, SOURCE, classify, engine_digest, inventory, load_fixture, summarize,
)


class PublicPythonBindingTests(unittest.TestCase):
    def test_line_accounting_and_utf8_names(self):
        raw = (
            "[case Palette]\n# flags: local\n"
            "if enabled:\n    shade=5\n"
            '图 = shade  # E: Name "shade" may be undefined\n'
            "other = enabled  # No error.\n[builtins fixtures/mini.pyi]\n\n"
            "[case Panel]\n"
            "label = 3\n"
        ).encode()
        result = inventory(raw)
        self.assertEqual(result["caseCount"], 2)
        self.assertEqual(result["selectedCases"], 1)
        self.assertEqual(result["lineCount"], 10)
        self.assertEqual([r["fixtureLine"] for r in result["lines"]], list(range(1, 11)))
        first, second = [r for r in result["lines"] if "span" in r]
        self.assertEqual((first["fixtureLine"], first["line"], first["column"]), (5, 4, 7))
        self.assertEqual(raw.split(b"\n", 1)[1][slice(*first["span"])], b"shade")
        self.assertEqual(second["label"], "silent")
        self.assertEqual(result["exclusions"]["stub directive"], 1)

    def test_read_position_only_and_ambiguous_diagnostic(self):
        raw = (
            "[case Layout]\n"
            "def canvas():\n"
            '    with place(tint) as tint:  # E: Name "tint" is used before definition\n'
            "        height=1  # No error.\n"
            '    width=unit+unit  # E: Name "unit" may be undefined\n'
            '    row=missing  # E: Name "missing" is absent\n'
            "    return row  # No used-before-def error because untyped.\n"
        ).encode()
        data = inventory(raw)
        self.assertEqual(data["lines"][2]["column"], 16)
        self.assertEqual(data["lines"][2]["scope"], "function_definition")
        self.assertEqual(data["lines"][3]["excluded"], "no identifier read")
        self.assertEqual(data["lines"][4]["excluded"], "ambiguous read")
        self.assertEqual(data["lines"][5]["label"], "other-error")
        self.assertEqual(data["lines"][6]["label"], "suppressed")

    def test_no_invented_silence(self):
        report = inventory(b"[case Plot]\nwidth = height\n# No used-before-def error.\n")
        self.assertEqual(report["selected"], 0)
        self.assertEqual(report["lines"][1]["excluded"], "unlabeled code")
        self.assertEqual(report["lines"][2]["excluded"], "standalone marker")
        with self.assertRaises(ValueError):
            inventory(b"[case A]\n[case A]\n")
        with self.assertRaises(ValueError):
            inventory(b"[case A]\n[file other.py]\n")
        with self.assertRaises(ValueError):
            inventory(b"[case A]\nt=5  # E: no source provided\n")

    def test_source_pinning_and_normalized_engine_digest(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / SOURCE).write_bytes(b"[case Dummy]\n")
            with self.assertRaises(ValueError):
                load_fixture(root)
            path = root / "sample.py"
            path.write_bytes(b"ab\r\n")
            first = engine_digest(root)
            path.write_bytes(b"ab\n")
            self.assertEqual(first, engine_digest(root))
            path.rename(root / "changed.py")
            self.assertNotEqual(first, engine_digest(root))

    def test_complete_exact_binding_only(self):
        row = dict(span=[10, 12], line=4)
        at = dict(start=10, end=12)
        answer = dict(file=FILE, language="python", line=4, byteOffset=at, facts={})
        for status in ("assigned", "missing", "mixed"):
            fact = dict(status=status, complete=True, reasons=[], byteOffset=at)
            answer["facts"]["binding"] = fact
            self.assertEqual(classify(answer, "binding", row), (status, None))
        fact["reasons"] = ["partial input"]
        self.assertEqual(classify(answer, "binding", row)[0], "unknown")
        fact.update(reasons=[], byteOffset=dict(start=11, end=12))
        self.assertEqual(classify(answer, "binding", row)[0], "invalid")
        self.assertEqual(classify(dict(answer, line=3), "binding", row)[0], "invalid")

    def test_precise_initialization_on_multiple_paths(self):
        point = dict(span=[4, 6], line=1)
        offset = dict(start=4, end=6)
        read = dict(id=3, byteOffset=offset, line=1, reasons=[], status="assigned", definitelyInitialized=True)
        other = dict(read, id=5, status="unassigned", definitelyInitialized=False)
        item = dict(complete=True, reasons=[], selectedUses=[3, 5], uses=[read, other])
        answer = dict(file=FILE, language="python", line=1, byteOffset=offset, facts={"initialization": item})
        self.assertEqual(classify(answer, "initialization", point), ("mixed", None))
        item["selectedUses"] = [5]
        self.assertEqual(classify(answer, "initialization", point), ("missing", None))
        other["reasons"] = ["incomplete"]
        self.assertEqual(classify(answer, "initialization", point)[0], "unknown")
        other.update(reasons=[], line=2)
        self.assertEqual(classify(answer, "initialization", point)[0], "invalid")
        item["selectedUses"] = []
        self.assertEqual(classify(answer, "initialization", point)[0], "unknown")

    def test_case_counts_do_not_sum_line_counts(self):
        rows = [dict(case=1, label="possibly-undefined", scope="module", status=status, reason="ambiguous")
                for status in ("missing", "mixed", "unknown")]
        result = summarize(rows, [{"case": 1}, {"case": 2}])
        group = result["labels"]["possibly-undefined"]
        self.assertEqual(group["caseOutcomes"], {"review+unknown": 1})
        self.assertEqual((group["lines"], group["cases"]), (3, 1))
        self.assertEqual(result["byCase"]["2"], {})


if __name__ == "__main__":
    unittest.main()
