import json
import unittest

from jstring.review_files import MAX_BYTES, decode


class TestReviewFiles(unittest.TestCase):
    def test_order_and_literal_paths(self):
        paths = ["画 图/[a]*.py", "-x.py", "A.py", "a.py", 'q".py', "😀.py"]
        for ascii_only in (True, False):
            data = json.dumps(paths, ensure_ascii=ascii_only, indent=2).encode()
            self.assertEqual(decode(b" \t" + data + b"\r\n", len(paths)), paths)

    def test_byte_limit_precedes_decoding(self):
        data = '["图.py"]'.encode().ljust(MAX_BYTES)
        self.assertEqual(decode(data, 1), ["图.py"])
        with self.assertRaisesRegex(ValueError, "2 MiB"):
            decode(data + b"\xff", 1)

    def test_count_limit_precedes_next_string(self):
        with self.assertRaisesRegex(ValueError, "max-files"):
            decode(b'["a.py","unterminated', 1)

    def test_invalid_input(self):
        for data in (
            b"", b"[]", b'""', b'[""]', b'["a",]', b'["a" "b"]', b'["a"][]',
            b'["a"', b'["a\n"]', br'["\x20"]', br'["\ud800"]', b'["\xff"]',
            b'\xef\xbb\xbf["a"]', '["a"]'.encode("utf-16"), b'[\v"a"]',
            b'[true]', b'[null]', b'[1]', b'[NaN]', b'[Infinity]', b'[-Infinity]',
            b'[{}]', b'["a",["b"]]', b"[" * 50000 + b"]" * 50000,
        ):
            with self.subTest(data=data[:30]), self.assertRaises(ValueError):
                decode(data, 2)

    def test_private_paths(self):
        for data in (
            b'["../secret"]', b'[".Git/secret"]', br'["dir\\secret"]',
            b'["/secret"]', br'["secret","\u0073ecret"]', b'["secret',
        ):
            with self.subTest(data=data), self.assertRaises(ValueError) as error:
                decode(data, 2)
            self.assertNotIn("secret", str(error.exception))
