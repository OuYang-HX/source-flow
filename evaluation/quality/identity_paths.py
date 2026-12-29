"""Exhaustive two-arm reference-copy exercises. No fixture code is executed."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from time import perf_counter

from jstring import Inspector

FILES = ("A.java", "a.js", "a.ts", "a.tsx", "a.ets", "a.py")
OPTIONS = tuple(product(("a", "b", "fresh"), ("a", "b", "left", "fresh")))


def expected(one, two):
    # Independent value semantics. Each evaluation of 'fresh' creates a
    # separate identity, even in consecutive assignments in one branch.
    def same(arm):
        x, y = arm
        return y == "left" or x == y and x != "fresh"
    x, y = same(one), same(two)
    return "may" if x != y else "must" if x else "distinct"


def render(file, one, two):
    py, java = file == "a.py", file == "A.java"
    fresh = "new Object()" if java else "[]" if py else "{}"
    def arm(seq):
        x, y = (fresh if n == "fresh" else n for n in seq)
        return (f"        left={x}\n        right={y}\n" if py
                else f"{{left={x}; right={y};}}")
    if py:
        return ("def render(flag):\n    a=[]\n    b=[]\n    if flag:\n" + arm(one)
                + "    else:\n" + arm(two) + "    return left\n")
    if java:
        header = "class A { Object render(boolean flag){ Object a=new Object(), b=new Object(), left, right;"
    else:
        param = "flag" if file == "a.js" else "flag: boolean"
        header = "function render(" + param + "){ let a={}, b={}, left, right;"
    return header + " if(flag)" + arm(one) + "else" + arm(two) + " return left; }" + ("}" if java else "")


def relation(fact, mode):
    if not fact["complete"]:
        return "unknown"
    variables = [v for v in fact["variables"] if v["visible"] and v["name"] in {"left", "right"}]
    if len(variables) != 2 or any(v["unknown"] or not v["objects"] for v in variables):
        return "unknown"
    ids = {v["id"] for v in variables}
    pairs = [p["relation"] for p in fact["pairs"] if {p["left"], p["right"]} == ids]
    if len(pairs) == 1:
        return pairs[0]
    if mode == "aliases" and not pairs and set(variables[0]["objects"]).isdisjoint(variables[1]["objects"]):
        return "distinct"
    return "unknown"


def run(file, mode):
    digest = sha256()
    truth, matrix = Counter(), Counter()
    changed = errors = 0
    cold = warm = 0.0
    for one, two in product(OPTIONS, repeat=2):
        source = render(file, one, two).encode()
        pos = source.index(b"return left") + 7
        label = expected(one, two)
        digest.update(source + b"\0" + label.encode() + b"\n")
        start = perf_counter()
        view = Inspector({file: source})
        answer = view.at(file, pos, pos + 4, facts=mode)
        again = perf_counter()
        repeat = view.at(file, pos, pos + 4, facts=mode)
        end = perf_counter()
        cold += again - start
        warm += end - again
        changed += answer != repeat
        pred = relation(answer["facts"][mode], mode)
        truth[label] += 1
        matrix[label + "/" + pred] += 1
        errors += pred in {"must", "distinct"} and pred != label
    return dict(inputSha256=digest.hexdigest(), cases=sum(truth.values()), oracle=dict(truth),
                expectedObserved=dict(matrix), falseDefinites=errors, changed=changed,
                coldMs=round(cold*1000, 4), repeatMs=round(warm*1000, 4))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--baseline", action="store_true")
    args = cli.parse_args()
    mode = "aliases" if args.baseline else "identities"
    results = {file: run(file, mode) for file in FILES}
    print(json.dumps(dict(mode=mode, results=results), sort_keys=True, indent=2))
    return int(any(row["falseDefinites"] or row["changed"] for row in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
