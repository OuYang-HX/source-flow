"""Small Java integer domains. No target is compiled or executed."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Reason
from jstring.conversions import _JAVA
from jstring.piecewise_copies import _differences, _wrap
from tests.test_composed_copies import FACT, drawing

MODE = {"copies": "piecewise"}


def inspect(body, expression="b-x", params="byte x"):
    view, ask, _ = drawing(body, expression, params)
    reply = view.decide(replace(ask, contract=MODE))
    assert reply.reason == Reason.SOLVED, reply.diagnostics
    return reply.answer["facts"][FACT]


class PiecewiseCopies(TestCase):
    def test_split_against_modular_oracle(self):
        for name, first, last in (("byte", -384, 382), ("char", -70, 65600), ("short", 32730, 32849)):
            kind = _JAVA[name]
            for delta in (-65539, -1, 0, 23, 65535):
                parts = _wrap([(first, last, -3)], delta, kind)
                self.assertLessEqual(len(parts), 8)
                at = first
                for lo, hi, shift in parts:
                    self.assertEqual(lo, at)
                    self.assertLessEqual(lo, hi)
                    for x in (lo, hi, (lo + hi) // 2):
                        residue = (x - 3 + delta) & ((1 << kind.bits) - 1)
                        if kind.signed and residue > kind.upper:
                            residue -= 1 << kind.bits
                        self.assertEqual(x + shift, residue)
                    at = hi + 1
                self.assertEqual(at, last + 1)

    def test_huge_narrowing_rejected_before_enumeration(self):
        self.assertIsNone(_wrap([(-(2**63), 2**63-1, 0)], 1, _JAVA["byte"]))
        self.assertIsNone(_wrap([(-1024, 1024, 0)], 0, _JAVA["byte"]))
        self.assertEqual(len(_wrap([(-128, 1919, 0)], 0, _JAVA["byte"])), 8)

    def test_disjoint_pieces(self):
        left = [(1, 3, 9), (8, 8, -1), (11, 13, 4)]
        right = [(-4, 0, 4), (2, 8, 3), (9, 9, 7), (12, 13, 8)]
        self.assertEqual(_differences(left, right), [(-4, -4), (6, 6)])
        self.assertEqual(_differences([(0, 2, 8)], [(4, 5, 9)]), [])

    def test_explicit_cast_and_unsigned_storage(self):
        for body, expected in [
            ("byte b=(byte)(x+1);", [-255, 1]),
            ("char b=(char)x;", [0, 65536]),
            ("int a=x+2; byte b=(byte)(a-1);", [-255, 1]),
            ("char a=(char)(x+2); int b=(byte)(a-1);", [-255, 1]),
            ("long a=x+2147483647; int b=(int)(a+2L);", [-2147483647]),
            ("int a=2147483647+x; long b=a+2L;", [-2147483647, 2147483649]),
            ("long a=2147483647L+x; long b=a+2;", [2147483649]),
        ]:
            with self.subTest(body=body):
                self.assertEqual(inspect(body)["values"], expected)

    def test_common_input_intersection(self):
        source = "byte a=(byte)(x+1); byte b=(byte)(x+2);"
        self.assertEqual(inspect(source, "b-a")["values"], [-255, 1])
        self.assertEqual(inspect(source, "a-b")["values"], [-1, 255])
        self.assertEqual(inspect(source + " if(x>125) return 0;", "b-a")["values"], [1])

    def test_chain_limit(self):
        chain = "int p0=x+1;" + "".join(f"int p{i}=p{i-1}+1;" for i in range(1, 9))
        self.assertEqual(inspect(chain, "p7-x")["values"], [8])
        # A prior exact answer at depth nine stays exact.
        self.assertEqual(inspect(chain, "p8-x")["values"], [9])
        for step in ("long p{i}=p{j}+1L;", "byte p{i}=(byte)(p{j}+1);"):
            with self.subTest(step=step):
                from jstring import piecewise_copies as solver
                chain = "int p0=x+1;" + "".join(step.format(i=i, j=i-1) for i in range(1, 9))
                self.assertIn(8, inspect(chain, "p7-x")["values"])
                view, req, _ = drawing(chain, "p8-x", "byte x")
                prior = view.decide(req).to_dict()
                with patch.object(solver, "_project", wraps=solver._project) as project:
                    actual = view.decide(replace(req, contract=MODE)).to_dict()
                    self.assertEqual(project.call_count, 1)
                self.assertEqual(actual, prior)

    def test_unrelated_or_changed_sources(self):
        for body, expr, params in [
            ("int a=x+1; byte b=(byte)(y+1);", "b-a", "byte x,byte y"),
            ("int a=x+1; int b=a+1; b++;", "b-x", "byte x"),
            ("int b=x*3;", "b-x", "byte x"),
            ("byte b=(byte)(x+1);", "b-x", "long x"),
            ("int b=4-x;", "b-x", "int x"),
        ]:
            with self.subTest(body=body):
                view, req, _ = drawing(body, expr, params)
                old = view.decide(req)
                new = view.decide(replace(req, contract=MODE))
                self.assertEqual(old.to_dict(), new.to_dict())

    def test_optional_evidence_cap_preserves_the_base(self):
        view, req, _ = drawing("byte b=(byte)(x-1);", "b-x", "byte x")
        prior = view.decide(req).to_dict()
        with patch("jstring.piecewise_copies.MAX_EVIDENCE", 0):
            self.assertEqual(view.decide(replace(req, contract=MODE)).to_dict(), prior)

    def test_option_scope_and_error_identity(self):
        for reverse in (False, True):
            view, req, _ = drawing("byte b=(byte)(x-1);", "b-x", "byte x")
            enhanced = replace(req, contract=MODE)
            original = view.decide(req).to_dict()
            batch = [req, enhanced] if not reverse else [enhanced, req]
            replies = view.decide_many(batch)
            self.assertEqual(replies[batch.index(req)].to_dict(), original)
            data = replies[batch.index(enhanced)].answer["facts"][FACT]
            self.assertEqual(data["values"], [-1, 255])
            data["values"].clear()
            self.assertEqual(view.decide(enhanced).answer["facts"][FACT]["values"], [-1, 255])
            self.assertEqual(view.decide(req).to_dict(), original)
        view, req, _ = drawing("byte b=(byte)(x-1);", "b-x", "byte x")
        with patch("jstring.piecewise_copies._wrap", side_effect=ValueError("fault")):
            with self.assertRaisesRegex(ValueError, "fault"):
                view.decide(replace(req, contract=MODE))
