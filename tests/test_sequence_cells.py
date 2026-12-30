import unittest
from dataclasses import FrozenInstanceError

from jstring.decision_errors import Exhausted, Unsupported
from jstring.sequence_cells import run


class N:
    def __init__(self, text):
        self.text = str(text).encode()


a, b, c = N("a"), N("b"), N("c")
zero, one = N(0), N(1)
red, blue = N(42), N(32767)
start, bind, paint, copy, end = map(N, "ABCDE")


def new(mode="shared", name=a, items=(red, blue), size=None):
    return ("new", start, name, mode, size, items)


def read(name=a, index=zero):
    return ("read", end, name, index)


class SequenceCellsTests(unittest.TestCase):
    def test_aliases(self):
        for lang in "c cpp go java javascript typescript tsx arkts python".split():
            mode = "native" if lang in ("c", "cpp") else "shared"
            binding = "infer" if lang == "go" else mode
            result = run(lang, (
                new(mode, size=N(2)), ("bind", bind, b, N("a"), binding),
                ("write", paint, b, one, (a, zero)),
                ("write", copy, a, zero, blue), read(a, one),
            ))
            self.assertEqual(result.aliases, (a, b))
            self.assertEqual(result.initial, (42, 32767))
            self.assertEqual(result.final, (32767, 42))
            self.assertEqual(result.origin, (end, paint, red))
            self.assertEqual(result.writes, (paint, copy))
            self.assertIs(result.allocation, start)
            self.assertEqual((result.storage, result.index, result.value), (mode, 1, 42))
            with self.assertRaises(FrozenInstanceError):
                result.value = 9

    def test_snapshot(self):
        for lang, binding in (("go", "infer"), ("rust", "value")):
            result = run(lang, (
                new("value"), ("write", paint, a, zero, one),
                ("bind", bind, b, a, binding), ("write", N("later"), a, zero, red),
                ("write", copy, b, zero, (b, zero)), read(b),
            ))
            self.assertEqual(result.initial, (1, 32767))
            self.assertEqual(result.final, result.initial)
            self.assertEqual(result.aliases, (b,))
            self.assertEqual(result.origin, (end, copy, bind, paint, one))
            self.assertEqual(result.writes, (copy,))
            self.assertIs(result.allocation, bind)

    def test_overwrite(self):
        result = run("python", (
            new(), new(name=b), ("write", paint, a, zero, one),
            ("write", copy, a, zero, (b, one)), read(),
        ))
        self.assertEqual(result.origin, (end, copy, blue))
        self.assertEqual(result.writes, (paint, copy))
        self.assertEqual(result.aliases, (a,))

    def test_invalid(self):
        for ops in ((), [], (new(),), (read(),), (new(), read(), read()),
                    (new(), new(), read()), (new(), read(c)), (new(), read(a, N(2))),
                    (new(size=one), read()), (new(items=()), read()),
                    (new("native"), read()), (new(), ("other",), read()),
                    (new(), ("bind", bind, b, a, "shared"), read()),
                    (new(), ("write", paint, a, one, (a,)), read())):
            with self.assertRaises(Unsupported):
                run("go", ops)
        for raw in ("_", "int", "x.y", "é", "0x"):
            with self.assertRaises(Unsupported):
                run("go", (new(name=N(raw)), read(N(raw))))
        for raw in ("-1", "+0", "00", "1 ", "0xff", "1_2", "32768", "9"*5000):
            with self.assertRaises(Unsupported):
                run("python", (new(items=(N(raw),)), read()))

    def test_limits(self):
        full = new("value", items=(red,) * 64)
        copies = tuple(("bind", bind, N(f"x{i}"), a, "infer") for i in range(8))
        self.assertEqual(run("go", (full,) + copies[:7] + (read(),)).value, 42)
        aliases = tuple(("bind", bind, N(f"x{i}"), a, "infer") for i in range(32))
        many = (new(items=(red,) * 64),) + aliases[:31]
        self.assertEqual(len(run("go", many + (read(),)).aliases), 32)
        writes = (("write", paint, a, zero, (a, zero)),) * 62
        self.assertEqual(len(run("go", (new(),) + writes + (read(),)).origin), 64)
        for prefix in ((full,) + copies, (new(),) + aliases,
                       (new(items=(one,) * 65),), (new(),) + writes + writes[:1]):
            with self.assertRaises(Exhausted):
                run("go", prefix + (read(),))
