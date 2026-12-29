"""Independent protocol for small, source-only primitive guards."""
from __future__ import annotations

import argparse
import hashlib
import json
import operator
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from fractions import Fraction
from math import ceil, floor
from pathlib import Path
from statistics import median
from time import perf_counter_ns


LANGUAGES = ("js", "ts", "py", "java", "go", "c", "cpp", "rs")
DYNAMIC = ("js", "ts", "py")
COMPARE = {"==": operator.eq, "!=": operator.ne, "<": operator.lt,
           "<=": operator.le, ">": operator.gt, ">=": operator.ge}
FLAGS = (False, True)


@dataclass(frozen=True)
class Question:
    extension: str
    family: str
    source: str
    span: tuple[int, int]
    verdict: str
    counts: tuple[int, int, int] | None


def _question(ext, family, statements, condition, outcomes):
    """None at top level requests abstention. None for one input means earlier exit."""
    header = {
        "js": "function preview(flag)", "ts": "function preview(flag: boolean): number",
        "py": "def preview(flag)", "java": "class Page { static int preview(boolean flag)",
        "rs": "fn preview(flag: bool) -> i32", "go": "package ui\nfunc preview(flag bool) int",
        "c": "int preview(_Bool flag)", "cpp": "int preview(bool flag)",
    }[ext]
    semi = "" if ext in ("py", "go") else ";"
    lines = [("#" if ext == "py" else "//") + " 布局", header + (":" if ext == "py" else " {")]

    def branch(test, statement):
        if ext == "py":
            return f"    if {test}:\n        {statement}"
        test = test if ext in ("rs", "go") else "(" + test + ")"
        return f"    if {test} {{ {statement}{semi} }}"

    for op, arg in statements:
        if op == "start":
            decl = {"js": "let n = ", "ts": "let n = ", "rs": "let mut n = ",
                    "go": "n := ", "py": "n = "}.get(ext, "int n = ")
            lines.append("    " + decl + str(arg) + semi)
        elif op == "choose":
            lines.append(branch("flag", f"n = {arg}"))
        elif op == "exit":
            lines.append(branch(arg, "return 0"))
        elif op == "raw":
            lines.append("    " + arg)
        else:
            raise ValueError(op)
    lines += [branch("§", "return 1"), "    return 2" + semi]
    if ext != "py":
        lines.append("} }" if ext == "java" else "}")
    prefix, suffix = ("\n".join(lines) + "\n").split("§")
    start = len(prefix.encode())
    counts, verdict = None, "unknown"
    if outcomes is not None:
        outcomes = tuple(outcomes)
        if len(outcomes) != 2 or any(x is not None and type(x) is not bool for x in outcomes):
            raise ValueError("expected two Boolean-input outcomes")
        yes = sum(x is True for x in outcomes)
        no = sum(x is False for x in outcomes)
        counts = (yes, no, 2 - yes - no)
        verdict = { (True, True): "mixed", (True, False): "always-true",
                    (False, True): "always-false", (False, False): "unreachable"}[bool(yes), bool(no)]
    return Question(ext, family, prefix + condition + suffix,
                    (start, start + len(condition.encode())), verdict, counts)


def _numbers(ext):
    # Fraction represents only exact small binary rationals in the real-division
    # cases. Integer division truncates toward zero except Python floor division.
    for low, high, divisor in ((-5, -4, 2), (5, 4, -2), (-3, 1, 4), (3, -6, -4), (7, 2, 8)):
        steps = (("start", low), ("choose", high))
        inputs = low, high
        ratios = tuple(Fraction(n, divisor) for n in inputs)
        for op in (("/", "//") if ext == "py" else ("/",)):
            quotient = (tuple(map(floor, ratios)) if op == "//" else ratios if ext in DYNAMIC
                        else tuple(map(int, ratios)))
            expr = f"n {op} {divisor}"
            family = "floor" if op == "//" else "dyadic" if ext in DYNAMIC else "truncate"
            yield _question(ext, family, steps, f"{expr} < 0", (q < 0 for q in quotient))
            yield _question(ext, family, steps, f"({expr}) * {divisor} == n",
                            (q * divisor == n for q, n in zip(quotient, inputs)))
            yield _question(ext, family, steps, f"{expr} == -2", (q == -2 for q in quotient))
        quotients = map(floor if ext == "py" else int, ratios)
        remainders = [n - q * divisor for n, q in zip(inputs, quotients)]
        yield _question(ext, "remainder", steps, f"n % {divisor} < 0", (r < 0 for r in remainders))
    if ext in DYNAMIC:
        for low, high in (("0.25", "-0.5"), ("-1.5", "0.75")):
            values = Fraction(low), Fraction(high)
            steps = (("start", low), ("choose", high))
            yield _question(ext, "decimal", steps, "n * 4 == 1", (n * 4 == 1 for n in values))
            yield _question(ext, "decimal", steps, "n / 0.5 < 0", (n / Fraction(1, 2) < 0 for n in values))
            yield _question(ext, "decimal", steps, "n + 0.25 <= 1", (n + Fraction(1, 4) <= 1 for n in values))


def _coercions(ext):
    # Keep the TypeScript call signature Boolean, but allow a mixed primitive
    # comparison at the local use without an invalid disjoint-type comparison.
    steps = (("raw", "let mark: any = flag;"),) if ext == "ts" else ()
    flag = "mark" if ext == "ts" else "flag"
    operators = list(COMPARE)
    if ext in ("js", "ts"):
        operators.extend(("===", "!=="))
    for token in operators:
        for number in (-1, 0, 1, 2):
            for reverse in FLAGS:
                left, right = (str(number), flag) if reverse else (flag, str(number))
                if token in ("===", "!=="):
                    truth = (token == "!==",) * 2
                    family = "strict"
                else:
                    compare = COMPARE[token]
                    truth = tuple(compare(number, int(b)) if reverse else compare(int(b), number)
                                  for b in FLAGS)
                    family = "equality" if token in ("==", "!=") else "order"
                yield _question(ext, family, steps, f"{left} {token} {right}", truth)
    conjunction, disjunction = ("and", "or") if ext == "py" else ("&&", "||")
    for text, outcome in (
        (f"({flag} {conjunction} 2) == 2", (False, True)),
        (f"({flag} {disjunction} 1) == 1", (True, True)),
        (f"({flag} {conjunction} 0) == 0", (True, True)),
        (f"({flag} {disjunction} -1) < 0", (True, False)),
        (f"{flag} + 1 > 1", (False, True)),
    ):
        yield _question(ext, "operand_value", steps, text, outcome)
    if ext != "py":
        yield _question(ext, "operand_type", steps, f"({flag} || 1) === 1", (True, False))
        yield _question(ext, "operand_type", steps, f"({flag} && 0) === 0", (False, True))


def _special(ext):
    if ext == "py":
        for a, b in ((-2, 0), (1, 2), (0, 3)):
            steps = (("start", a), ("choose", b))
            values = a, b
            for text, outcomes in (
                ("-2 <= n < 2", [v >= -2 and v < 2 for v in values]),
                ("n < 1 <= n + 1", [v < 1 and 1 <= v + 1 for v in values]),
                ("n != 0 < 6 // n", [v != 0 and 0 < floor(Fraction(6, v)) for v in values]),
                ("n == n <= 4 != n", [v <= 4 and 4 != v for v in values]),
            ):
                yield _question(ext, "comparison_chain", steps, text, outcomes)
    if ext == "js":
        steps = (("raw", "if (flag) { var n = 2; }"),)
        for text, outcomes in (
            ("n === 2", (False, True)), ("n !== 2", (True, False)),
            ("n === undefined", (True, False)), ("n === null", (False, False)),
            ("n == null", (True, False)), ("n > 0", (False, True)),
            ("(n || 2) === 2", (True, True)), ("n === n", (True, True)),
        ):
            yield _question(ext, "var_join", steps, text, outcomes)
        yield _question(ext, "var_declaration", (("raw", "var n;"),),
                        "n === undefined", (True, True))
        yield _question(ext, "var_redeclaration",
                        (("raw", "var n = 1;"), ("raw", "var n;")), "n === 1", (True, True))
    if ext in ("c", "cpp"):
        for text, outcomes in (("flag == 1", FLAGS), ("flag <= 1", (True, True)),
                               ("0 < flag", FLAGS), ("flag > 1", (False, False))):
            yield _question(ext, "promotion", (), text, outcomes)


def _control(ext):
    conjunction, disjunction = ("and", "or") if ext == "py" else ("&&", "||")
    negated = "not flag" if ext == "py" else "!flag"
    steps = (("start", 0), ("choose", 2))
    yield _question(ext, "nonzero_rhs", steps, f"n != 0 {conjunction} 4 / n == 2", FLAGS)
    yield _question(ext, "nonzero_rhs", steps, f"n == 0 {disjunction} 4 / n == 2", (True, True))
    yield _question(ext, "flag_pair", (), f"flag {conjunction} {negated}", (False, False))
    yield _question(ext, "flag_pair", (), f"flag {disjunction} {negated}", (True, True))
    yield _question(ext, "single_exit", (("exit", "flag"),), negated, (True, None))
    yield _question(ext, "no_visit", (("exit", "flag"), ("exit", negated)), "flag", (None, None))

    # No source for the companion configuration. Neither a single value
    # nor both values can be inferred by enumerating the Boolean flag alone.
    external = {"java": "Theme.compact", "rs": "theme::compact()", "go": "compact",
                "c": "compact()", "cpp": "compact()"}.get(ext, "compact")
    before = (("raw", "extern int compact(void);"),) if ext in ("c", "cpp") else ()
    for op in (conjunction, disjunction):
        yield _question(ext, "open_setting", before, f"flag {op} {external}", None)
    if ext in ("js", "py"):
        body = "if (flag) { let n = 1; }" if ext == "js" else "if flag: n = 1"
        yield _question(ext, "absent_local", (("raw", body),), "n == 1", None)


def corpus():
    questions = []
    for ext in LANGUAGES:
        if ext in DYNAMIC:
            questions.extend(_coercions(ext))
        questions.extend(_numbers(ext))
        questions.extend(_special(ext))
        questions.extend(_control(ext))
    return questions


def fingerprint(questions):
    data = json.dumps([asdict(q) for q in questions], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def assess(question, answer):
    """Require the exact observation and both per-flag outcome totals."""
    start, end = question.span
    position = {"start": start, "end": end}
    report = answer["facts"]["guards"]
    if answer["byteOffset"] != position or report["byteOffset"] != position:
        raise ValueError("wrong guard position")
    verdict = report["verdict"]
    complete = report["complete"]
    if type(complete) is not bool or not isinstance(report["reasons"], list):
        raise ValueError("invalid guard status")
    if not complete:
        if verdict != "unknown" or not report["reasons"]:
            raise ValueError("unexplained or inconsistent abstention")
        return "abstained" if question.counts is None else "unknown"
    if verdict not in ("always-true", "always-false", "mixed", "unreachable") or report["reasons"]:
        raise ValueError("inconsistent guard proof")
    if question.counts is None:
        return "unsupportedClaim"
    if verdict != question.verdict:
        return "wrongVerdict"
    if (report["domain"] != "boolean-parameters" or report["inputs"] != 2
            or question.extension in DYNAMIC and not report.get("assumptions")):
        return "wrongDomain"
    counts = tuple(report["counts"][name] for name in ("true", "false", "excluded"))
    if any(type(x) is not int for x in counts) or counts != question.counts:
        return "wrongCounts"
    return "correct"


def _timing(values):
    if not values:
        return {"queries": 0}
    return {"queries": len(values), "medianUs": round(median(values) / 1000, 2),
            "p95Us": round(sorted(values)[ceil(len(values) * 0.95) - 1] / 1000, 2)}


def evaluate():
    from jstring import Inspector

    questions = corpus()
    totals, reasons = Counter(), Counter()
    groups = {k: defaultdict(Counter) for k in ("extension", "family", "verdict")}
    first, repeat, rows = [], [], []
    for q in questions:
        file = "Page." + q.extension
        report, error = {}, None
        try:
            start = perf_counter_ns()
            inspector = Inspector({file: q.source})
            answer = inspector.at(file, *q.span, facts="guards")
            middle = perf_counter_ns()
            replay = inspector.at(file, *q.span, facts="guards")
            end = perf_counter_ns()
            first.append(middle - start)
            repeat.append(end - middle)
            if answer != replay:
                raise ValueError("unstable report")
            report = answer["facts"]["guards"]
            status = assess(q, answer)
        except Exception as exc:
            status, error = "error", f"{type(exc).__name__}: {exc}"
        if status in ("unknown", "abstained", "error"):
            reasons[error or str(report.get("reasons"))] += 1
        for group in (totals, *(by[getattr(q, key)] for key, by in groups.items())):
            group["total"] += 1
            group[status] += 1
        rows.append({"extension": q.extension, "family": q.family, "span": list(q.span),
                     "expected": q.verdict, "expectedCounts": list(q.counts) if q.counts else None,
                     "observed": report.get("verdict"), "counts": report.get("counts"),
                     "assumptions": report.get("assumptions"), "reasons": report.get("reasons"),
                     "status": status, "error": error})
    return {"policy": 1, "sha256": fingerprint(questions), "totals": totals, "groups": groups,
            "diagnostics": reasons, "first": _timing(first), "repeat": _timing(repeat), "queries": rows}


def compare(reference, candidate):
    if any(reference[k] != candidate[k] for k in ("policy", "sha256")):
        raise ValueError("incompatible corpus or policy")
    transitions, delta, changed = Counter(), Counter(), []
    for i, (before, after) in enumerate(zip(reference["queries"], candidate["queries"], strict=True)):
        if any(before[k] != after[k] for k in ("extension", "family", "span", "expected", "expectedCounts")):
            raise ValueError("nonmatching position or truth")
        a, b = before["status"], after["status"]
        transitions[f"{a} -> {b}"] += 1
        delta.update(retained=int(a == b == "correct"), gained=int(a != "correct" and b == "correct"),
                     lost=int(a == "correct" and b != "correct"),
                     newWrong=int(not a.startswith("wrong") and b.startswith("wrong")),
                     newUnsupported=int(a != "unsupportedClaim" and b == "unsupportedClaim"),
                     newError=int(a != "error" and b == "error"))
        if a != b:
            changed.append(i)
    return {"transitions": transitions, "delta": delta, "changedStatusIndices": changed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    result = evaluate()
    if args.compare:
        result["comparison"] = compare(json.loads(args.compare.read_text(encoding="utf-8")), result)
    print(json.dumps(result, sort_keys=True, indent=2))
