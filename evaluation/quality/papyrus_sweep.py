"""Development-only stress test. Does not contribute to the registered trial."""
from collections import Counter
from hashlib import sha256
import random

from jstring import Inspector, Request
from . import ruler_probe as grade
from .replay import _check, _json

TYPES = ("byte", "short", "char", "int", "long")
BITS = dict(zip(TYPES, (8, 16, 16, 32, 64), strict=True))
SOURCE_DIGEST = "b81057025698e82758c23586b9060233ccec42c0fab8c229a5f1fa8ece4a5c3e"


def _cast(value, kind):
    modulus = 1 << BITS[kind]
    value %= modulus
    return value if kind == "char" or value < modulus // 2 else value - modulus


def _case(rng, number):
    names, kind, env = ["x"], {"x": "byte"}, {"x": list(range(-128, 128))}
    statements = []
    for i in range(rng.randint(1, 11)):
        name = f"a{i}"
        src = rng.choice(names) if rng.random() < .38 else names[-1]
        off = rng.choice((0, 1, 255, 32768, 65535, 2147483647, 2147483630, 4294967296, 777888999))
        op = rng.choice(("+", "-"))
        suffix = "L" if off > 2147483647 or rng.random() < .25 else ""
        width = "long" if suffix or kind[src] == "long" else "int"
        cast = rng.choice(TYPES)
        declared = rng.choice((cast, "int", "long") if cast in TYPES[:4] else ("long",))
        expr = f"({cast}) ({src} {op} {off}{suffix})"
        statements.append(f"{declared} {name} = {expr};")
        env[name] = [_cast(_cast(v + off if op == "+" else v - off, width), cast) for v in env[src]]
        kind[name] = declared
        names.append(name)
    a, b = rng.choice(names[:-1]), names[-1]
    if rng.random() < .5:
        a, b = b, a
    storage = "long" if "long" in (kind[a], kind[b]) else "int"
    expr = f"{a} - {b}"
    code = "class Paper { static long draw(byte x) {" + " ".join(statements) + "return " + expr + "; } }"
    start = code.rindex(expr)
    values = sorted({_cast(x-y, storage) for x, y in zip(env[a], env[b], strict=True)})
    return dict(source=code, start=start, end=start + len(expr), group="regular", family="algebra",
                file="Paper.java", language="java", inputs=256, reached=256, guard=False, id=str(number),
                values=values, storage=storage)


def measure():
    rng = random.Random(251231)
    counts, failures, seen = Counter(), [], sha256()
    for i in range(1200):
        case = _case(rng, i)
        seen.update(case["source"].encode())
        view = Inspector({case["file"]: case["source"]})
        selection, label = grade._truth(case)
        replies = [view.decide(Request(case["file"], case["start"], case["end"], grade.FACT,
                                       {"copies": opt})).to_dict() for opt in ("composed", "piecewise")]
        before, after = grade._pair(selection, label, replies)
        counts[before["metric"] + "/" + after["metric"]] += 1
        if (after["valuesExclude"] or after["intervalExcludes"] or not after["valid"]
                or before["strictSuccess"] and not after["strictSuccess"]):
            failures.append(i)
    _check(seen.hexdigest() == SOURCE_DIGEST, "different development inputs")
    return dict(seed=251231, programs=1200, inputs=1200*256, sha256=seen.hexdigest(),
                transitions=counts, review=failures)


if __name__ == "__main__":
    import sys
    sys.stdout.buffer.write(_json(measure()))
