import unittest

from evaluation.quality.sqlite_lessons import Skip, label, locate


class TestLessons(unittest.TestCase):
    def test_bounds(self):
        for body in (b'CASE WHEN FALSE THEN 99 ELSE 7 END',
                     b'COALESCE(NULLIF(3,2), IFNULL(0,1))',
                     b'IIF(7 BETWEEN 2 AND 8, 3, 6)',
                     b'((8 * 9) IN (5, 4)) IS NOT TRUE',
                     b'~12 + -4 % 7'):
            raw = b'\n SELECT\t'+body+b'  ;\n'
            start, end = locate(raw)
            self.assertEqual(raw[start:end], body)

    def test_exclusions(self):
        for body in (b'3 FROM tab', b'9, 3', b'3; SELECT 8', b'4--5',
                     b'1/*c*/', b'$var', b'[item]', b"'text'", b'2.3',
                     b'unk(1)', b'(4', b'0x40', b'2 -> 3', b'2AND 7'):
            with self.subTest(body=body), self.assertRaises(Skip):
                locate(b'SELECT '+body)

    def test_list_contents(self):
        self.assertIsNone(label(b'{}'))
        self.assertEqual(label(b' -45 '), -45)
        for inner in (b'', b' ', b'NULL', b'1 2', b'{{}}', b'3.4'):
            with self.assertRaises(Skip):
                label(inner)
