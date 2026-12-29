"""Offline checks with tiny synthetic Java declarations and manifest metadata."""
import hashlib
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from evaluation.cwe import juliet


class JulietTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "small.zip"
        self.name = "CWE476_NULL_Pointer_Dereference__binary_if_02.java"
        self.member = dict(juliet._frame())[self.name]
        self.source = """/* 汉字 good1() bad() */
class Example {
    void bad() {
        int a = 1;
    }
    void good() { good1(); good2(); }
    void good1() {}
    void good2() { String text = "bad()"; }
    void helper() {}
}
""".replace("\n", "\r\n").encode()
        self.block = (
            f'<testcase><file path="{self.name}">'
            '<flaw name="CWE-476: toy" line="4"/></file></testcase>'
        )

    def load(self):
        with ZipFile(self.path, "w") as archive:
            archive.writestr("Java/manifest.xml", "<container>" + self.block + "</container>")
            archive.writestr(self.member.file, self.source)
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        with patch.object(juliet, "SHA256", digest), patch.object(
            juliet, "_frame", return_value=[(self.name, self.member)]
        ):
            return juliet.load_juliet(self.path)

    def test_digest_checked_before_zip_parsing(self):
        self.path.write_bytes(b"not a ZIP")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            juliet.load_juliet(self.path)

    def test_template_frame_independent_of_source_and_matches(self):
        frame = dict(juliet._frame())
        self.assertEqual(len(frame), 195)
        self.assertEqual(Counter(item.cwe for item in frame.values()), {369: 72, 476: 123})
        variants = Counter(item.variant for item in frame.values())
        self.assertEqual(variants, {**{f"{i:02}": 11 for i in range(1, 18)}, "31": 8})
        self.assertNotIn("CWE369_Divide_by_Zero__float_zero_divide_01.java", frame)
        self.assertNotIn("CWE476_NULL_Pointer_Dereference__String_41.java", frame)

    def test_shared_bytes_wrapper_exclusion_and_empty_negative(self):
        # Stray closing tags in unrelated groups and nonselected variants
        # must not make the target methods disappear.
        self.block = (
            '<testcase><file path="CWE190_toy.java"/></testcase></testcase>'
            '<testcase><file path="CWE369_toy__float_zero_divide_01.java"/></testcase>'
            '<testcase><file path="CWE476_toy_51a.java"/><file path="CWE476_toy_51b.java"/></testcase>'
            + self.block
        )
        cases, stats = self.load()
        self.assertEqual([(c.method, c.label, c.flaw_lines) for c in cases], [
            ("bad", True, (4,)), ("good1", False, ()), ("good2", False, ()),
        ])
        self.assertTrue(all(c.source is cases[0].source for c in cases))
        self.assertEqual(cases[0].source, self.source)
        self.assertEqual((cases[0].start_line, cases[0].end_line), (3, 5))
        self.assertEqual(self.source[cases[1].start:cases[1].end], b"void good1() {}")
        self.assertEqual(stats["manifest_testcases"], 4)
        self.assertEqual(stats["manifest_extra_closing_tags"], 1)
        self.assertEqual(stats["by_cwe"]["476"]["manifest_files"], 3)
        self.assertEqual(stats["by_cwe"]["369"]["float_testcases"], 1)
        self.assertEqual(stats["by_family"]["binary_if"], stats["by_variant"]["02"])
        self.assertEqual(stats["by_variant"]["02"], {
            "selected_files": 1, "selected_methods": 3, "positive": 1, "negative": 2, "flaw_lines": 1,
        })

    def test_multiple_flaw_lines_are_one_positive_method(self):
        self.name = "CWE369_Divide_by_Zero__int_zero_modulo_31.java"
        self.member = dict(juliet._frame())[self.name]
        self.source = self.source.replace(b"good1", b"goodG2B").replace(b"good2", b"goodB2G")
        self.block = (
            f'<testcase><file path="{self.name}"><flaw name="CWE-369: toy" line="4"/>'
            '<flaw name="CWE-369: toy" line="3"/></file></testcase>'
        )
        cases, stats = self.load()
        self.assertEqual([c.method for c in cases], ["bad", "goodG2B", "goodB2G"])
        self.assertEqual(cases[0].flaw_lines, (4, 3))
        self.assertEqual((stats["positive"], stats["negative"], stats["flaw_lines"]), (1, 2, 2))

    def test_missing_or_inconsistent_labels_fail_closed(self):
        original = self.block
        for block in ("", original * 2, original.replace('line="4"', 'line="7"'),
                      original.replace("CWE-476", "CWE-369")):
            with self.subTest(block=block), self.assertRaises(ValueError):
                self.block = block
                self.load()
        self.block = original
        self.source = self.source.replace(b"void good1() {}", b"")
        with self.assertRaisesRegex(ValueError, "method set"):
            self.load()
