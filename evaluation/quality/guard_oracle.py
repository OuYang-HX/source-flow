"""A small finite-domain reference for whole Boolean conditions, without eval."""
from __future__ import annotations

import argparse
import hashlib
import json
import operator
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from itertools import product
from math import ceil
from statistics import median

EXTENSIONS = ("java", "py", "js", "go", "ts", "rs")
VERDICTS = ("always-true", "always-false", "unreachable", "mixed", "unknown")
LEGACY = ("state", "constraints", "reachability", "relations")
OPS = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le,
       ">": operator.gt, ">=": operator.ge, "+": operator.add, "-": operator.sub,
       "*": operator.mul}


@dataclass(frozen=True)
class Problem:
    family: str
    inputs: tuple[str, ...]
    steps: tuple
    condition: tuple


def problem(family, variables, steps, condition):
    """Two independent Boolean switches produce each integer in {-1, 0, 1}."""
    inputs, prefix = [], []
    for name in variables:
        low, high = name + "Low", name + "High"
        inputs.extend((low, high))
        prefix.extend((("let", name, 0), ("when", low, name, -1), ("when", high, name, 1)))
    return Problem(family, tuple(inputs), tuple(prefix) + steps, condition)


def problems():
    comparisons = ("<", "<=", "==", "!=", ">=", ">")
    for op in comparisons:
        yield problem("literal", "", (("let", "x", 2),), (op, "x", 2))
        yield problem("repeat", "x", (), (op, "x", "x"))
        yield problem("range", "x", (), (op, "x", 0))
        yield problem("narrow", "x", (("stop", ("<", "x", 0)), ("stop", (">", "x", 0))),
                      (op, "x", 0))
        yield problem("increment", "x", (("let", "prior", "x"), ("add", "x", 1)),
                      (op, "prior", "x"))
        yield problem("merge", "xy", (("when", ("<", "x", "y"), "x", "y"),),
                      (op, "x", "y"))
        yield problem("transitive", "xyz",
                      (("stop", (">", "x", "y")), ("stop", (">=", "y", "z"))),
                      (op, "x", "z"))
    for op in ("==", "!="):
        yield problem("difference", "x", (), (op, ("-", "x", "x"), 0))
        yield problem("empty", "x", (("stop", ("<", "x", 1)), ("stop", (">=", "x", 1))),
                      (op, "x", "x"))
        yield problem("empty_order", "xy",
                      (("stop", ("<", "x", "y")), ("stop", ("<=", "y", "x"))),
                      (op, "x", "y"))
        yield problem("overwrite", "xy", (("stop", ("!=", "x", "y")), ("set", "x", 1)),
                      (op, "x", "y"))
        yield problem("paired_updates", "xy",
                      (("stop", ("!=", "x", "y")), ("add", "x", 1), ("add", "y", 1)),
                      (op, "x", "y"))
        quotient = (op, ("/", "x", "x"), 1)
        yield problem("nonzero", "x", (("stop", ("==", "x", 0)),), quotient)
        yield problem("short_or", "x", (), ("or", ("==", "x", 0), quotient))
        yield problem("short_and", "x", (), ("and", ("!=", "x", 0), quotient))
        yield problem("skip_rhs", "x", (("stop", ("!=", "x", 0)),),
                      ("or", ("==", "x", 0), quotient))
    for op in ("and", "or"):
        yield problem("split_order", "xy", (), (op, ("<", "x", "y"), ("<=", "y", "x")))
        yield problem("two_signs", "xy", (), (op, ("<", "x", 0), (">", "y", 0)))
    yield problem("flip", "x", (("stop", (">=", "x", 0)), ("add", "x", 1)), (">=", "x", 0))
    yield problem("kill", "xy", (("stop", (">=", "x", 0)), ("set", "x", "y")), ("<", "x", 0))
    yield problem("guard_update", "x", (("stop", ("==", "x", 0)), ("add", "x", -1)),
                  ("!=", "x", 0))
    yield problem("positive_square", "x", (), (">=", ("*", "x", "x"), 0))
    for op in ("and", "or"):
        yield Problem("flags", ("wide", "tall"), (),
                      (op, ("==", "wide", "tall"), ("!=", "wide", "tall")))


def _value(expr, env):
    if isinstance(expr, str):
        return env[expr]
    if not isinstance(expr, tuple):
        return expr
    op, left, right = expr
    a = _value(left, env)
    if op == "and":
        return a and _value(right, env)
    if op == "or":
        return a or _value(right, env)
    b = _value(right, env)
    if op == "/":
        if b == 0 or a % b:
            raise ArithmeticError("no common exact integer quotient")
        return a // b
    return OPS[op](a, b)


def _outcome(p, bits):
    env = dict(zip(p.inputs, bits, strict=True))
    for step in p.steps:
        op, key, *args = step
        if op == "stop":
            if _value(key, env):
                return None
        elif op == "when":
            if _value(key, env):
                env[args[0]] = _value(args[1], env)
        elif op == "add":
            env[key] += _value(args[0], env)
        elif op in ("let", "set"):
            env[key] = _value(args[0], env)
        else:
            raise ValueError(op)
    value = _value(p.condition, env)
    if type(value) is not bool:
        raise ValueError("condition must be Boolean")
    return value


@dataclass(frozen=True)
class Truth:
    verdict: str
    yes: int = 0
    no: int = 0
    skipped: int = 0


def enumerate_domain(p, limit=64):
    if 2 ** len(p.inputs) > limit:
        return Truth("unscored")
    try:
        counts = Counter(_outcome(p, bits) for bits in product((False, True), repeat=len(p.inputs)))
    except ArithmeticError:
        return Truth("unscored")
    yes, no = counts[True], counts[False]
    if not yes and not no:
        verdict = "unreachable"
    elif yes and no:
        verdict = "mixed"
    else:
        verdict = "always-true" if yes else "always-false"
    return Truth(verdict, yes, no, counts[None])


def _expression(expr, py):
    if not isinstance(expr, tuple):
        return str(expr)
    op, left, right = expr
    if not py:
        op = {"and": "&&", "or": "||"}.get(op, op)
    elif op == "/":
        op = "//"

    def operand(value):
        text = _expression(value, py)
        return f"({text})" if isinstance(value, tuple) else text

    return f"{operand(left)} {op} {operand(right)}"


@dataclass(frozen=True)
class Query:
    family: str
    file: str
    source: str
    seed: tuple[int, int]
    truth: Truth


def render(p, ext):
    py = ext == "py"
    param, signature, decl = {
        "java": ("boolean {}", "class Page {{ static int layout({})", "int "),
        "py": ("{}", "def layout({})", ""),
        "js": ("{}", "function layout({})", "let "),
        "ts": ("{}: boolean", "function layout({}): number", "let "),
        "go": ("{} bool", "package ui\nfunc layout({}) int", ""),
        "rs": ("{}: bool", "fn layout({}) -> i32", "let mut "),
    }[ext]
    head = signature.format(", ".join(param.format(key) for key in p.inputs))
    semi = "" if ext in ("py", "go") else ";"
    rows = [("#" if py else "//") + " 布局", head + (":" if py else " {")]

    def branch(condition, statement):
        if py:
            return f"    if {condition}:\n        {statement}"
        test = condition if ext in ("go", "rs") else f"({condition})"
        return f"    if {test} {{ {statement}{semi} }}"

    for op, key, *args in p.steps:
        if op == "stop":
            rows.append(branch(_expression(key, py), "return 0"))
        elif op == "when":
            rows.append(branch(_expression(key, py), f"{args[0]} = {_expression(args[1], py)}"))
        else:
            left = (decl if op == "let" else "") + key
            assign = ":=" if op == "let" and ext == "go" else "+=" if op == "add" else "="
            rows.append(f"    {left} {assign} {_expression(args[0], py)}{semi}")
    rows.append(branch("§", "return 1"))
    rows.append("    return 2" + semi)
    if not py:
        rows.append("} }" if ext == "java" else "}")
    prefix, suffix = ("\n".join(rows) + "\n").split("§")
    condition = _expression(p.condition, py)
    start = len(prefix.encode())
    return Query(p.family, "Page." + ext, prefix + condition + suffix,
                 (start, start + len(condition.encode())), enumerate_domain(p))


def corpus():
    return [render(p, ext) for p in problems() for ext in EXTENSIONS]


def fingerprint(queries):
    payload = json.dumps([asdict(q) for q in queries], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _check_position(offset, seed):
    actual = (offset["start"], offset["end"])
    if actual != seed or any(type(x) is not int for x in actual):
        raise ValueError("wrong selected byte range")


def project(fact, answer, source, seed):
    """Convert only conclusive evidence, without looking at the oracle."""
    _check_position(answer["byteOffset"], seed)
    row = answer["facts"][fact]
    complete = row["complete"]
    if type(complete) is not bool or not isinstance(row["reasons"], list):
        raise ValueError("invalid completion status")
    if not complete and not row["reasons"]:
        raise ValueError("incomplete without reasons")
    if fact == "guards":
        _check_position(row["byteOffset"], seed)
        verdict = row["verdict"]
        if verdict not in VERDICTS or complete != (verdict != "unknown"):
            raise ValueError("inconsistent verdict")
        return verdict, verdict
    if not complete:
        return "unknown", "incomplete"
    if fact in ("relations", "reachability") and row.get("mayReach") is False:
        if row.get("value") is not None:
            raise ValueError("value in an excluded block")
        return "unreachable", "excluded-block"
    if fact == "reachability":
        return "unknown", "possible-block"
    if fact == "relations" and row.get("mayReach") is not True:
        return "unknown", "unconfirmed-block"
    value = row.get("value")
    if type(value) is bool:
        raw = "always-true" if value else "always-false"
        # In this grammar every statement before the complete selected test
        # terminates normally except explicit early returns. A non-empty
        # abstract block alone does not establish concrete reachability.
        if b"return " in source.encode()[:seed[0]]:
            return "unknown", "conditional-" + raw
        return raw, raw
    if isinstance(value, list) and all(type(v) is bool for v in value) and len(set(value)) == 2:
        return "unknown", "boolean-candidates"
    return "unknown", "no-boolean-proof"


def grade(expected, actual):
    if expected == "unscored":
        return "unscored"
    if actual in ("unknown", "error"):
        return actual
    return "correct" if expected == actual else "wrong"


def _timing(ns):
    if not ns:
        return {"queries": 0}
    return {"queries": len(ns), "medianUs": round(median(ns) / 1000, 2),
            "p95Us": round(sorted(ns)[ceil(len(ns) * 0.95) - 1] / 1000, 2)}


def evaluate(fact, queries=None):
    from jstring import Inspector

    if fact not in (*LEGACY, "guards"):
        raise ValueError(fact)
    if queries is None:
        queries = corpus()
    totals, evidence = Counter(), Counter()
    by_truth, by_language, by_family = (defaultdict(Counter) for _ in range(3))
    first, repeat, rows = [], [], []
    for q in queries:
        diagnostic = None
        try:
            start = time.perf_counter_ns()
            inspector = Inspector({q.file: q.source})
            answer = inspector.at(q.file, *q.seed, facts=fact)
            middle = time.perf_counter_ns()
            replay = inspector.at(q.file, *q.seed, facts=fact)
            end = time.perf_counter_ns()
            first.append(middle - start)
            repeat.append(end - middle)
            if answer != replay:
                raise ValueError("changed on repeat")
            actual, raw = project(fact, answer, q.source, q.seed)
            if actual == "unknown":
                diagnostic = answer["facts"][fact]["reasons"]
        except Exception as exc:
            actual = raw = "error"
            diagnostic = f"{type(exc).__name__}: {exc}"
        result = grade(q.truth.verdict, actual)
        evidence[raw] += 1
        for counter in (totals, by_truth[q.truth.verdict], by_language[q.file.split(".")[-1]],
                        by_family[q.family]):
            counter["total"] += 1
            counter[result] += 1
        rows.append({"family": q.family, "file": q.file, "seed": list(q.seed),
                     "truth": asdict(q.truth), "prediction": actual, "evidence": raw,
                     "grade": result, "diagnostic": diagnostic})
    return {"sha256": fingerprint(queries), "policy": 1, "fact": fact, "totals": totals,
            "byTruth": by_truth, "byLanguage": by_language, "byFamily": by_family,
            "evidence": evidence, "first": _timing(first), "repeat": _timing(repeat),
            "queries": rows}


def compare(before, after):
    """Return per-position changes for the same fact, inputs and policy."""
    if any(before[k] != after[k] for k in ("sha256", "fact", "policy")):
        raise ValueError("incompatible evaluations")
    delta, transitions, changed = Counter(), Counter(), []
    for i, (old, new) in enumerate(zip(before["queries"], after["queries"], strict=True)):
        if any(old[k] != new[k] for k in ("family", "file", "seed", "truth")):
            raise ValueError("mismatched query")
        a, b = old["grade"], new["grade"]
        transitions[f"{a} -> {b}"] += 1
        delta.update(retained=int(a == b == "correct"), lost=int(a == "correct" and b != "correct"),
                     gained=int(a != "correct" and b == "correct"),
                     newWrong=int(a != "wrong" and b == "wrong"),
                     newErrors=int(a != "error" and b == "error"))
        if old["prediction"] != new["prediction"]:
            changed.append(i)
    return {"delta": delta, "transitions": transitions, "changedQueryIndices": changed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--facts", required=True, choices=(*LEGACY, "guards"))
    parser.add_argument("--compare", type=argparse.FileType("r", encoding="utf-8"))
    args = parser.parse_args()
    report = evaluate(args.facts)
    if args.compare:
        report["comparison"] = compare(json.load(args.compare), report)
    print(json.dumps(report, indent=2, sort_keys=True))
