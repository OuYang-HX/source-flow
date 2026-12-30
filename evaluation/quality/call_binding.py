"""Frozen Python binding projections, with hand-written slot assignments."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path


@dataclass(frozen=True)
class Example:
    group: str
    source: str
    span: tuple[int, int]
    expected: str
    stage: str
    issues: tuple[str, ...]
    slots: tuple[int | None, ...]
    states: str
    positional: int
    replaced: int


def examples():
    """Literal binding vectors follow Python 3.13. No target is evaluated."""
    def make(group, source, states="", slots=(), pos=0, issues="", stage="binding", replaced=0):
        prefix, tail = source.split("«")
        call, suffix = tail.split("»")
        span = len(prefix.encode()), len((prefix + call).encode())
        verdict = "unknown" if stage == "unknown" else "incompatible" if issues else "compatible"
        return Example(group, prefix + call + suffix, span, verdict, stage,
                       tuple(sorted(issues.split())), tuple(slots), states, pos, replaced)

    def bind(group, formals, actuals, states, slots, pos, issues="", stage="binding", replaced=0):
        text = f"def panel({formals}):\n    return 0\n«panel({actuals})»\n"
        return make(group, text, states, slots, pos, issues, stage, replaced)

    # State codes: b bound, d default, m missing, x multiple sources,
    # c nonempty collector, e empty collector, u binding has not started.
    yield bind("plain", "", "", "", (), 0)
    yield bind("plain", "row, col", "2, 5", "bb", (0, 1), 2)
    yield bind("plain", "row, col", "col=5, row=2", "bb", (1, 0), 0)
    yield bind("plain", "row, col=5", "2", "bd", (0,), 1)
    yield bind("plain", "row, col=5", "col=4", "mb", (1,), 0, "missingRequired")
    yield bind("plain", "row, col", "2, 3, 4", "bb", (0, 1, None), 3, "tooManyPositional")
    yield bind("plain", "row, col=5", "2, row=3", "xd", (0, 0), 1, "duplicateBinding")
    yield bind("plain", "row", "tone=1", "m", (None,), 0, "missingRequired unexpectedKeyword")
    yield bind("plain", "row=2", "row=2, row=4", "u", (None, None), 0, "duplicateKeyword", "syntax")
    yield bind("plain", "x, *, y", "1, x=2, z=3", "xm", (0, 0, None), 1,
               "duplicateBinding unexpectedKeyword missingRequired")

    signature = "row: int, /, col=1, *, ink, size: int=3"
    yield bind("modes", signature, "2, ink=7", "bdbd", (0, 2), 1)
    yield bind("modes", signature, "ink=7, col=2, size=3", "mbbb", (2, 1, 3), 0, "missingRequired")
    yield bind("modes", signature, "row=2, ink=7", "mdbd", (None, 2), 0,
               "positionalOnlyKeyword missingRequired")
    yield bind("modes", signature, "2, 3, 5", "bbmd", (0, 1, None), 3,
               "tooManyPositional missingRequired")
    yield bind("modes", signature, "2, 3, size=1, ink=2", "bbbb", (0, 1, 3, 2), 2)
    yield bind("modes", "x=1, /, *, y=2", "x=3", "dd", (None,), 0, "positionalOnlyKeyword")
    yield bind("modes", "*, x, y=4", "", "md", (), 0, "missingRequired")
    yield bind("modes", "*, x", "1, x=2", "b", (None, 0), 1, "tooManyPositional")
    yield bind("modes", "x, /, y", "1, y=2, x=3", "bb", (0, 1, None), 1, "positionalOnlyKeyword")

    yield bind("tuple", "x, y, z", "*(1, 2), 3", "bbb", (0, 1, 2), 3)
    yield bind("tuple", "x, y", "*((1,)), *(), *(2,)", "bb", (0, 1), 2)
    yield bind("tuple", "x, y=1", "y=3, *(7,)", "bb", (0, 1), 1)
    yield bind("tuple", "x, y=1", "x=3, *(7,)", "xd", (0, 0), 1, "duplicateBinding")
    yield bind("tuple", "x, y=1", "*()", "md", (), 0, "missingRequired")
    yield bind("tuple", "x", "*((1, 2),)", "b", (0,), 1)
    yield bind("tuple", "", "*(3,)", "", (None,), 1, "tooManyPositional")
    yield bind("tuple", "x, *, shade", "shade=4, *(2,3)", "bb", (0, None, 1), 2, "tooManyPositional")

    yield bind("mapping", "x, y", "**{'y':3, 'x':4}", "bb", (1, 0), 0)
    yield bind("mapping", "x, y", "**{'x':1}, y=2", "bb", (0, 1), 0)
    yield bind("mapping", "x, y", "1, **({'y':3})", "bb", (0, 1), 1)
    yield bind("mapping", "x, y", "**{'x':1, 'y':2, 'x':4}", "bb", (0, 1), 0, replaced=1)
    yield bind("mapping", "x", "**{'x':1, \"x\":2, 'x':3}", "b", (0,), 0, replaced=2)
    yield bind("mapping", "x=1", "**{}", "d", (), 0)
    yield bind("mapping", "x", "**{'x':3}, **{'x':2}", "u", (None, None), 0, "duplicateKeyword", "expansion")
    yield bind("mapping", "x", "x=3, **{'x':2}", "u", (None, None), 0, "duplicateKeyword", "expansion")
    yield bind("mapping", "x", "**{'x':2}, x=3", "u", (None, None), 0, "duplicateKeyword", "expansion")
    yield bind("mapping", "x", "3, **{'x':2}", "x", (0, 0), 1, "duplicateBinding")
    yield bind("mapping", "x=1", "**{'line-art':2}", "d", (None,), 0, "unexpectedKeyword")
    yield bind("mapping", "x, /, *, y", "*(1,), **{'y':3}", "bb", (0, 1), 1)
    yield bind("mapping", "横, *, 纵", "**{'纵':4, '横':5}", "bb", (1, 0), 0)
    yield bind("mapping", "K", "K=1", "b", (0,), 0)
    yield bind("mapping", "K", "**{'K':1}", "m", (None,), 0, "unexpectedKeyword missingRequired")

    var = "x, /, *rest, ink=2, **options"
    yield bind("collect", var, "1", "bede", (0,), 1)
    yield bind("collect", var, "1, 2, 3, x=4, ink=5", "bcbc", (0, 1, 1, 3, 2), 3)
    yield bind("collect", var, "x=1", "medc", (3,), 0, "missingRequired")
    yield bind("collect", var, "1, **{'row width':3}", "bedc", (0, 3), 1)
    yield bind("collect", "*rest", "rest=1", "e", (None,), 0, "unexpectedKeyword")
    yield bind("collect", "**opts", "1, opts=2", "c", (None, 0), 1, "tooManyPositional")
    yield bind("collect", "*rest: int, **opts: int", "1, 2, rest=3, opts=4", "cc", (0, 0, 1, 1), 2)
    yield bind("collect", "x, **opts", "1, x=3", "xe", (0, 0), 1, "duplicateBinding")
    yield bind("collect", "**opts", "**{'a':1}, **{'a':2}", "u", (None, None), 0,
               "duplicateKeyword", "expansion")
    yield bind("collect", "x=1, /, **opts", "x=3", "dc", (1,), 0)
    yield bind("collect", "*rest, shade", "*(2,3)", "cm", (0, 0), 2, "missingRequired")
    yield make("scope", "def blend(x, *, y): return x\n"
               "def sketch(p): return «blend(y=p, *(1,))»\n", "bb", (0, 1), 1)
    yield make("scope", "def draw(row=1): return row\n"
               "a=draw()\nb=«draw(other=2)»\n", "d", (None,), 0, "unexpectedKeyword")
    yield make("scope", "# 注释\r\ndef 画(横, *, 纵): return 横\r\n"
               "«画(4, **{'纵': 1})»\r\n", "bb", (0, 1), 1)

    base = "def plot(x=1): return x\n"
    for group, source in (
        ("dynamic", base + "def sketch(a): return «plot(*a)»"),
        ("dynamic", base + "def sketch(a): return «plot(**a)»"),
        ("dynamic", base + "def sketch(a): return «plot(**{a:1})»"),
        ("dynamic", base + "def sketch(a): return «plot(*(1, *a))»"),
        ("dynamic", base + "def sketch(a): return «plot(**{'x':1, **a})»"),
        ("dynamic", base + "def sketch(a): return «plot(*a,x=2)»"),
        ("dynamic", base + "def sketch(a): return «plot(2, **a)»"),
        ("dynamic", base + "«plot(*[1])»"),
        ("dynamic", base + "«plot(**{1:2})»"),
        ("dynamic", base + r"«plot(**{'\x78':1})»"),
        ("dynamic", base + "«plot(**{f'x':2})»"),
        ("dynamic", base + "«plot(x for x in (1,2))»"),
        ("dynamic", base + "«plot(**{},*(1,))»"),
        ("dynamic", base + "«plot(x=1, 2)»"),
        ("resolution", "«plot(1)»\n" + base),
        ("resolution", base + "def sketch(plot): return «plot(1)»"),
        ("resolution", base + "def sketch():\n    a=«plot(1)»\n    plot=2\n    return a"),
        ("resolution", base + base + "«plot(1)»"),
        ("resolution", base + "copy=plot\n«copy(1)»"),
        ("resolution", base + "plot.__defaults__=()\n«plot()»"),
        ("resolution", "@style\n" + base + "«plot(1)»"),
        ("resolution", "def sketch():\n    def plot(x): return x\n    return «plot(1)»"),
        ("resolution", "def sketch(obj): return «obj.plot(1)»"),
        ("resolution", "def plot(x,x): return x\n«plot(1,2)»"),
        ("resolution", "def plot(x=2,y): return x\n«plot(1,2)»"),
        ("resolution", base + "«plot(1»"),
        ("budget", base + "«plot(*(" + "1,"*65 + "))»"),
        ("budget", base + "«plot(**{'"+ "z"*257 + "':2})»"),
        ("budget", base + "«plot(**{" + "'x':1,"*65 + "})»"),
        ("budget", "def plot("+",".join("p"+str(i) for i in range(65))+"): return 0\n«plot()»"),
    ):
        yield make(group, source + "\n", stage="unknown")


def manifest():
    cases = [asdict(case) for case in examples()]
    assert len({(c["source"], c["span"]) for c in cases}) == len(cases)
    return cases


def digest(data):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(canonical.encode()).hexdigest()


def inventory(cases):
    return dict(count=len(cases), sha256=digest(cases),
                groups=dict(Counter(c["group"] for c in cases)),
                labels=dict(Counter(c["expected"] for c in cases)),
                stages=dict(Counter(c["stage"] for c in cases)))


def measure(source, span, fact):
    from jstring import Inspector
    file = "palette.py"
    return Inspector({file: source}).at(file, *span, facts=fact)["facts"][fact]


def grade(case, answer, fact):
    """Comparisons include category, parameter identity, packing and issue set."""
    expected = case["expected"]
    verdict = answer.get("contract", "unknown")
    if expected == "unknown":
        return "protected" if not answer.get("complete") and verdict == "unknown" else "overclaim"
    if not answer.get("complete") or verdict == "unknown":
        return "unknown"
    if expected != verdict:
        return "wrong-direction"
    if sorted(answer["issues"]) != sorted(case["issues"]):
        return "wrong-issues"
    if fact == "arity":
        return "coarse"
    params = answer["parameters"]
    actuals = answer["arguments"]
    states = {"bound": "b", "default": "d", "missing": "m", "duplicate": "x",
              "collected": "c", "empty": "e", "unbound": "u"}
    if (answer["stage"] != case["stage"] or answer["positional"] != case["positional"]
            or answer["keywords"] != len(case["slots"]) - case["positional"]
            or answer["replaced"] != case["replaced"]
            or tuple(a["parameter"] for a in actuals) != tuple(case["slots"])
            or "".join(states[p["binding"]] for p in params) != case["states"]):
        return "wrong-shape"
    if not answer.get("assumptions"):
        return "missing-premise"
    return "conditional"


def assess(fact, query=measure):
    cases = manifest()
    rows = []
    for i, c in enumerate(cases):
        answer = query(c["source"], c["span"], fact)
        rows.append(dict(index=i, group=c["group"], outcome=grade(c, answer, fact), answer=answer))
    return dict(inventory=inventory(cases), fact=fact,
                outcomes=dict(Counter(r["outcome"] for r in rows)), rows=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("freeze", "arity", "call_binding"))
    p.add_argument("output", type=Path)
    args = p.parse_args()
    if args.mode == "freeze":
        cases = manifest()
        result = dict(inventory=inventory(cases), cases=cases)
    else:
        result = assess(args.mode)
    with args.output.open("x", encoding="utf8") as out:
        json.dump(result, out, sort_keys=True, ensure_ascii=False, indent=2)
        out.write("\n")
    print(result["inventory"], result.get("outcomes", {}))


if __name__ == "__main__":
    main()
