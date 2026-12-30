"""Deterministic classroom cases. Java text is output only."""
import hashlib
import itertools
import json
import operator
from pathlib import Path

REGISTRATION = Path(__file__).parent / "results/stable_cases/registration.json"
BYTE = range(-128, 128)
SHORT = range(-32768, 32768)
REL = {"==": operator.eq, "!=": operator.ne, "<": operator.lt,
       "<=": operator.le, ">": operator.gt, ">=": operator.ge}


def i32(n):
    return (n + 2**31) % 2**32 - 2**31


def add(x, y):
    return i32(x + y)


def sub(x, y):
    return i32(x - y)


def mul(x, y):
    return i32(x * y)


def _plans():
    # Each plan pairs a printable body with a function of the original arguments.
    # The callback yields None outside the selected branch.
    for rel, compare in REL.items():
        def test(left, right):
            return f"{left} {rel} {right}"

        def plan(group, domain, pre, cond, result, model):
            return (group, domain, pre, cond, result,
                    lambda *args, compare=compare: model(compare, *args), False, "int")

        yield plan("chain_root", "byte", "int a = x; int b = a; int c = b;",
                   test("c", "-17"), "x + 9",
                   lambda f, x: add(x, 9) if f(x, -17) else None)
        yield plan("root_chain", "short", "int a = x; int b = a; int c = b;",
                   test("2047", "x"), "c * -7",
                   lambda f, x: mul(x, -7) if f(2047, x) else None)
        yield plan("shift_root", "short", "int a = x - 13; int b = a;",
                   test("b", "-32779"), "x",
                   lambda f, x: x if f(sub(x, 13), -32779) else None)
        yield plan("root_shift", "byte", "int a = x; int b = a + 37;",
                   test("x", "123"), "b",
                   lambda f, x: add(x, 37) if f(x, 123) else None)
        yield plan("siblings", "byte", "int a = x + 2; int b = x - 5;",
                   test("126", "a"), "b",
                   lambda f, x: sub(x, 5) if f(126, add(x, 2)) else None)
        yield plan("sum", "pair", "int a = x; int b = a;",
                   test("b", "y") + " && y >= 124", "x + y",
                   lambda f, x, y: add(x, y) if f(x, y) and y >= 124 else None)
        yield plan("difference", "pair", "int a = x + 4; int b = a;",
                   test("y", "b"), "x - y",
                   lambda f, x, y: sub(x, y) if f(y, add(x, 4)) else None)
        yield plan("round_trip", "pair", "int a = x; int b = y;",
                   test("a", "y") + " && b <= x", "a - b",
                   lambda f, x, y: sub(x, y) if f(x, y) and y <= x else None)
        yield plan("either", "byte", "int a = x - 6; int b = a;",
                   test("b", "-130") + " || x == 125", "x",
                   lambda f, x: x if f(sub(x, 6), -130) or x == 125 else None)
        yield plan("boundary", "short", "int a = x + 2147450880;",
                   test("a", "2147483645"), "x - 1",
                   lambda f, x: sub(x, 1) if f(add(x, 2147450880), 2147483645) else None)

    for k in (-120, -3, 5, 122):
        def guard(group, pre, cond, result, model, domain="pair", kind="int"):
            return (group, domain, pre, cond, result,
                    lambda *args, k=k: model(k, *args), True, kind)

        yield guard("impossible", f"int a = x + {k}; int b = a;",
                    f"b < x + {k}", "x",
                    lambda n, x: x if add(x, n) < add(x, n) else None, "byte")
        yield guard("parameter_write", "int a = x; x = y;",
                    f"a <= {k}", "x - a",
                    lambda n, x, y: sub(y, x) if x <= n else None)
        yield guard("local_write", "int a = x; int b = a; a = y;",
                    f"a >= {k}", "b + x",
                    lambda n, x, y: add(x, x) if y >= n else None)
        yield guard("shadow_blocks", "int b; { int a = x; b = a; } { int a = y; b = a - b; }",
                    f"b == {k}", "x + y",
                    lambda n, x, y: add(x, y) if sub(y, x) == n else None)
        yield guard("wrap_shift", "int a = x + 2147483644;",
                    f"a < 0 && x >= {k}", "x",
                    lambda n, x: x if add(x, 2147483644) < 0 and x >= n else None, "byte")
        yield guard("widen_after", "int a = x; long b = a * 100000003;",
                    f"x >= {k}", "b + 9L",
                    lambda n, x: mul(x, 100000003) + 9 if x >= n else None, "byte", "long")
        yield guard("widen_before", "long a = x; long b = a * 100000003;",
                    f"x <= {k}", "b - 9L",
                    lambda n, x: x * 100000003 - 9 if x <= n else None, "byte", "long")


def _fixture(index, spec):
    group, domain, pre, cond, result, model, protection, kind = spec
    name = f"Stable{index:03d}"
    params = "byte x, byte y" if domain == "pair" else f"{domain} x"
    prefix = (f"class {name} {{\n  static {kind} value({params}) {{\n"
              f"    {pre}\n    if ({cond}) {{ return ")
    source = prefix + result + "; }\n    return 0;\n  }\n}\n"
    axes = {"byte": (BYTE,), "short": (SHORT,), "pair": (BYTE, BYTE)}[domain]
    values = set()
    digest = hashlib.sha256()
    matched = 0
    for samples, args in enumerate(itertools.product(*axes), 1):
        value = model(*args)
        if value is not None:
            matched += 1
            values.add(value)
            digest.update(f"{samples}:{value}\n".encode())
    expected = dict(min=min(values, default=None), max=max(values, default=None),
                    values=sorted(values) if len(values) <= 6 else None)
    start = len(prefix.encode())
    return dict(id=name, file=name + ".java", group=group, type=kind,
                source=source, start=start, end=start + len(result.encode()),
                protection=protection, samples=samples, matched=matched,
                distinct=len(values), digest=digest.hexdigest(), expected=expected)


def fixtures():
    return [_fixture(i, spec) for i, spec in enumerate(_plans(), 1)]


def frozen():
    return json.loads(REGISTRATION.read_text(encoding="utf-8"))


if __name__ == "__main__":
    with REGISTRATION.open("x", encoding="utf-8") as output:
        json.dump(fixtures(), output, ensure_ascii=False, sort_keys=True, indent=2)
        output.write("\n")
