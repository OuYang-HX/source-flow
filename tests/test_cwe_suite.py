"""Offline manifest integrity checks and an optional read of the pinned SARD archive."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from evaluation.cwe import juliet, suite


class SuiteTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "suite.zip"
        self.files = {
            "Java/src/a/CWE190_A.java": b"// one\n\nclass A {}",
            "Java/src/b/CWE190_B.java": b"class B {}",
            "Java/src/b/CWE190_C.java": b"class C {}",
            "Java/src/c/CWE111_Test.java": b"// one\r\nclass Test {}\r\n",
            "Java/src/a/Main.java": b"",
            "Java/src/b/Main.java": b"",
        }
        self.raw = """<testcases>
          <testcase>
            <file path="CWE111_Test.java">
              <flaw line="2"/><flaw line="1"/><flaw line="2"/>
              <flaw line="0"/><flaw line="3"/>
            </file>
            <file path="JNITest.dll"/><file path="libJNITest.so"/>
          </testcase></testcase>
          <testcase>
            <file path="CWE190_B.java"/>
            <file path="CWE190_A.java"><flaw line="3" name="CWE-191: toy"/></file>
          </testcase></testcase>
          <testcase><file path="CWE190_C.java"></file></testcase>
        </testcases>"""
        self.expected = {
            "manifest_testcases": 3, "manifest_files": 6, "manifest_extra_closing_tags": 2,
            "java_files": 4, "excluded_non_java": ["JNITest.dll", "libJNITest.so"],
            "cwes": 2, "flaws": 6, "cases_without_flaws": 1,
        }

    @contextmanager
    def opened(self):
        with ZipFile(self.path, "w") as archive:
            archive.writestr("Java/manifest.xml", self.raw)
            for path, source in self.files.items():
                archive.writestr(path, source)
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        with patch.object(juliet, "SHA256", digest), patch.object(suite, "_EXPECTED", self.expected):
            with suite.open_suite(self.path) as result:
                yield result

    def test_digest_before_zip_parsing(self):
        self.path.write_bytes(b"not a ZIP")
        with self.assertRaisesRegex(ValueError, "SHA-256"), suite.open_suite(self.path):
            self.fail("unverified archive opened")

    def test_manifest_order_unannotated_case_and_original_lines(self):
        with self.opened() as (archive, cases, summary):
            first = "Java/src/c/CWE111_Test.java"
            self.assertEqual(cases, (
                suite.SuiteCase(1, 111, (suite.Member(first, (2, 1, 2, 0, 3)),)),
                suite.SuiteCase(2, 190, (
                    suite.Member("Java/src/b/CWE190_B.java", ()),
                    suite.Member("Java/src/a/CWE190_A.java", (3,)),
                )),
                suite.SuiteCase(3, 190, (suite.Member("Java/src/b/CWE190_C.java", ()),)),
            ))
            self.assertEqual(archive.mode, "r")
            self.assertEqual(archive.read(cases[0].files[0].path), self.files[first])
            self.assertEqual(json.loads(json.dumps(summary)), {
                **self.expected, "archive_sha256": juliet.SHA256,
                "out_of_range_flaws": [
                    {"case": 1, "path": first, "line": line, "source_lines": 2}
                    for line in (0, 3)
                ],
            })
        self.assertIsNone(archive.fp)

    def test_incomplete_malformed_or_unaccounted_blocks_rejected(self):
        original = self.raw
        for change in (
            original + "<testcase>",
            original.replace("</file>", "</bad>", 1),
            original.replace('<flaw line="1"/>', '<flaw line="invalid"/>'),
            original.replace("</testcases>", '<file path="extra.java"/></testcases>'),
            original.replace("</testcases>", '<flaw line="2"/></testcases>'),
            original + "</testcase>",
            original.replace('<file path="CWE190_C.java"></file>', ""),
            original.replace('<flaw line="2"/>', "", 1),
        ):
            self.raw = change
            with self.subTest(raw=change), self.assertRaises(ValueError), self.opened():
                self.fail("invalid manifest accepted")

    def test_reject_missing_repeated_or_ambiguous_member(self):
        for name in ("missing.java", "CWE190_B.java", "unknown.dll"):
            original = self.raw
            self.raw = original.replace("CWE190_C.java", name)
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "member"), self.opened():
                self.fail("unresolvable member accepted")
            self.raw = original
        self.files["Java/src/a/CWE190_B.java"] = b""
        with self.assertRaisesRegex(ValueError, "ambiguous"), self.opened():
            self.fail("ambiguous basename accepted")


@unittest.skipUnless(os.getenv("JULIET_JAVA_ZIP"), "set JULIET_JAVA_ZIP for the fixed NIST corpus")
class CorpusTests(unittest.TestCase):
    def test_complete_suite(self):
        with suite.open_suite(Path(os.environ["JULIET_JAVA_ZIP"])) as (archive, cases, summary):
            self.assertEqual(len(cases), 28_881)
            self.assertTrue(all(case.number == i for i, case in enumerate(cases, 1)))
            self.assertEqual(len({case.cwe for case in cases}), 112)
            self.assertEqual(len({f.path for c in cases for f in c.files}), 46_177)
            self.assertEqual(sum(len(f.lines) for c in cases for f in c.files), 37_277)
            self.assertEqual(sum(not any(f.lines for f in c.files) for c in cases), 3_455)
            first, = cases[0].files
            self.assertTrue(first.path.endswith("/CWE111_Unsafe_JNI__console_01.java"))
            self.assertEqual(first.lines, (55,))
            self.assertTrue(archive.read(first.path))
            self.assertEqual(summary["manifest_files"], 46_179)
            self.assertEqual(summary["manifest_extra_closing_tags"], 2)
            self.assertEqual(summary["archive_sha256"], juliet.SHA256)
            self.assertEqual(summary["out_of_range_flaws"], [])
            self.assertEqual(json.loads(json.dumps(summary)), summary)
