"""Synthetic, parse-only regression tests."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from evaluation.quality.test262_values import _scan, load


class TestValues(TestCase):
    def test_coordinates(self):
        name = "bitwise-xor/demo.js"
        raw = """// 雪 assert.sameValue(1 ^ 1, 0)
        "if (1 ^ 1 !== 0) throw err";
        assert.sameValue(((6 ^ 3)), (5), 'demo');
        if (((-2 ^ 3)) !== -3) { throw fail; }
        """.encode()
        row, cases = _scan(name, raw)
        self.assertEqual(row["candidates"], 2)
        self.assertEqual([(raw[c["start"]:c["end"]], c["expected"]) for c in cases],
                         [(b"6 ^ 3", 5), (b"-2 ^ 3", -3)])
        held = int.from_bytes(sha256(name.encode()).digest(), "big") % 5 == 0
        self.assertTrue(all(c["split"] == ("held" if held else "calibration") for c in cases))

    def test_abstentions(self):
        row, cases = _scan("bitwise-not/demo.js", b"""
        if (~2 != -3) throw fail;
        if (~2 !== -3) record();
        assert.sameValue(~4n, -5n);
        assert.sameValue(~x, expected);
        assert.sameValue(~x, +0);
        assert.sameValue(~x, -0);
        assert.sameValue(~x, 1 + 3);
        assert.sameValue((~x) + 3, 1);
        function inner(){ assert.sameValue(~2, -3); }
        """)
        self.assertFalse(cases)
        self.assertEqual(row["excluded"], dict(unsupported_assertion=2, bigint=1,
                         unsupported_label=4, no_direct_directory_operator=1))

    def test_integrity(self):
        with self.assertRaises(ValueError):
            _scan("bitwise-not/demo.js", b"assert.sameValue(~4,")
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "manifest"):
                load(Path(tmp))
