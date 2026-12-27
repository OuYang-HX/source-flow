import unittest

from jstring.line_map import LineMap


class LineMapTests(unittest.TestCase):
    def assert_maps(self, old, new, text):
        mapping = LineMap(old, new)
        before, after = old.index(text), new.index(text)
        a = (before, before + len(text))
        b = (after, after + len(text))
        self.assertEqual(mapping.map_old(*a), b)
        self.assertEqual(mapping.map_new(*b), a)

    def test_insert_delete_and_utf8_columns(self):
        code = 'caption("标题", TITLE)\r\nfooter("确定")'.encode()
        old = b"before\r\n" + code
        new = "首页\r\n\r\n".encode() + code
        for part in (code, b"TITLE", "确定".encode()):
            self.assert_maps(old, new, part)
        mapping = LineMap(old, new)
        self.assertIsNone(mapping.map_old(0, 6))
        self.assertIsNone(mapping.map_new(0, 6))

    def test_line_ending_changes_allow_body_only(self):
        old = b"caption(A)\r\ncaption(B)"
        new = b"caption(A)\ncaption(B)\n"
        self.assert_maps(old, new, b"caption(A)")
        self.assert_maps(old, new, b"caption(B)")
        mapping = LineMap(old, new)
        self.assertIsNone(mapping.map_old(0, len(old)))
        self.assertIsNone(mapping.map_new(0, new.index(b"\n") + 1))
        self.assertIsNone(mapping.map_new(len(new) - 1, len(new)))

    def test_moved_blocks_and_changed_lines(self):
        old = b"header\ncaption(TITLE)\nfooter\n"
        new = b"footer\nheader\ncaption(TITLE)\n"
        self.assert_maps(old, new, b"header\ncaption(TITLE)\n")
        self.assert_maps(old, new, b"footer")
        self.assertIsNone(LineMap(old, new).map_old(0, len(old)))
        for change in (b"header\ncaption(OTHER)\nfooter\n",
                       b"header\nmore\ncaption(TITLE)\nfooter\n"):
            self.assertIsNone(LineMap(old, change).map_old(0, len(old)))
        self.assertIsNone(LineMap(old, b"header\nlabel(TITLE)\nfooter\n").map_old(
            old.index(b"TITLE"), old.index(b"TITLE") + 5))

    def test_repeated_lines_require_unambiguous_context(self):
        row = b"caption(TITLE)\n"
        for old, new in ((row, row * 2), (row * 2, row), (row * 2, row * 3)):
            mapping = LineMap(old, new)
            self.assertIsNone(mapping.map_old(0, len(row)))
            self.assertIsNone(mapping.map_new(0, len(row)))
        block = b"header\n" + row * 2 + b"footer\n"
        self.assert_maps(block, b"intro\n" + block, block)
        edited = block.replace(row, row + b"extra\n", 1)
        self.assertIsNone(LineMap(block, edited).map_old(7, 7 + len(row)))

    def test_repeated_lines_at_verified_file_boundaries(self):
        old = b"}\nfirst()\n}\nedit()\n}\nlast()\n}\n"
        new = old.replace(b"edit()", b"longer()")
        self.assert_maps(old, new, b"}\nfirst()")
        self.assert_maps(old, new, b"last()\n}\n")
        self.assertIsNone(LineMap(old, new + b"}\n").map_old(len(old) - 2, len(old)))

    def test_invalid_and_empty_ranges(self):
        for mapping in (LineMap(b"abc", b"abc"), LineMap(b"abc", b"abc\n")):
            for bounds in ((-1, 1), (0, 0), (2, 1), (1, 4), (False, 1), (0, 1.5)):
                self.assertIsNone(mapping.map_old(*bounds))
                self.assertIsNone(mapping.map_new(*bounds))
        self.assertIsNone(LineMap(b"", b"").map_old(0, 1))
        self.assertIsNone(LineMap(b"", b"abc").map_new(0, 3))

    def test_budget_per_side_and_identity_fast_path(self):
        with self.assertRaises(ValueError):
            LineMap(b"", b"", max_lines=0)
        small = b"title\nfooter"
        self.assertFalse(LineMap(small, small + b"\n", max_lines=2).limited)
        large = b"caption()\n" * 50_000 + small
        for a, b in ((large, small), (small, large)):
            mapping = LineMap(a, b)
            self.assertTrue(mapping.limited)
            self.assertIsNone(mapping.map_old(0, 1))
            self.assertIsNone(mapping.map_new(0, 1))
        mapping = LineMap(large, large, max_lines=1)
        self.assertFalse(mapping.limited)
        self.assertEqual(mapping.map_new(0, len(large)), (0, len(large)))
