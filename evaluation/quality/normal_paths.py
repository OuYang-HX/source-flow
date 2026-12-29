"""Independent normal-evaluation labels and public-response scoring. No engine imports."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import product
import json
from pathlib import Path


EXTENSIONS = ("js", "ts", "tsx", "py")
VERDICTS = {"true": "always-true", "false": "always-false"}
FROZEN = "c4f5e32fd75eced97031e91422e2a6953d5a8e640d9e0c7733400d601fae8d31"


def _logic():
    """Tables in FF, FT, TF, TT order. X means the evaluation raises."""
    a, b, yes, no, stop = "a", "b", "T", "F", "X"

    def neg(x):
        return ("not", x)

    def both(*args):
        return ("and", *args)

    def either(*args):
        return ("or", *args)

    def choose(test, left, right):
        return ("if", test, left, right)

    return [
        (either(a, neg(a)), "TTTT"),
        (both(a, neg(a)), "FFFF"),
        (either(neg(both(a, b)), both(b, a)), "TTTT"),
        (both(a, either(b, neg(a)), neg(b)), "FFFF"),
        (both(either(a, b), neg(a), neg(b)), "FFFF"),
        (either(both(a, b), neg(a), neg(b)), "TTTT"),
        (choose(a, a, neg(a)), "TTTT"),
        (choose(a, neg(a), a), "FFFF"),
        (choose(a, b, neg(b)), "TFFT"),
        (either(both(a, b), both(neg(a), neg(b))), "TFFT"),
        (both(either(a, b), neg(both(a, b))), "FTTF"),
        (either(a, both(neg(b), b)), "FFTT"),
        (both(a, either(a, b)), "FFTT"),
        (either(both(a, neg(a), stop), yes), "TTTT"),
        (both(either(a, neg(a), stop), no), "FFFF"),
        (choose(both(a, neg(a)), stop, yes), "TTTT"),
        (choose(either(b, neg(b)), no, stop), "FFFF"),
        (choose(a, either(a, stop), neg(a)), "TTTT"),
        (choose(neg(b), both(b, stop), neg(b)), "FFFF"),
        (either(both(a, stop), neg(a)), "TTXX"),
        (both(either(a, stop), neg(a)), "XXFF"),
        (choose(b, yes, stop), "XTXT"),
        (choose(b, stop, no), "FXFX"),
        (both(a, b, stop), "FFFX"),
        (either(a, b, stop), "XTTT"),
        (either(both(a, stop), b), "FTXX"),
        (both(either(a, stop), b), "XXFT"),
        (choose(b, a, stop), "XFXT"),
        (both(either(a, neg(a)), stop), "XXXX"),
        (either(both(a, neg(a)), stop), "XXXX"),
        (choose(a, stop, stop), "XXXX"),
        (choose(a, both(a, stop), either(a, stop)), "XXXX"),
        (either(stop, yes), "XXXX"),
        (both(stop, no), "XXXX"),
        (choose(stop, a, a), "XXXX"),
        (either(yes, stop), "TTTT"),
        (both(no, stop), "FFFF"),
    ]


def _abstract(expr, env):
    """Interpret only T/F/X symbols. Never evaluate a generated expression."""
    if isinstance(expr, str):
        return env.get(expr, expr)
    op, *args = expr
    first = _abstract(args[0], env)
    if first == "X":
        return first
    if op == "not":
        return {"T": "F", "F": "T"}[first]
    if op == "if":
        return _abstract(args[1 if first == "T" else 2], env)
    stop = {"and": "F", "or": "T"}[op]
    for child in args[1:]:
        if first in (stop, "X"):
            break
        first = _abstract(child, env)
    return first


def _render(expr, py):
    if isinstance(expr, str):
        return {"a": "north", "b": "west", "T": "True" if py else "true",
                "F": "False" if py else "false", "X": "()[0]" if py else "null[0]"}[expr]
    op, *args = expr
    parts = [_render(arg, py) for arg in args]
    if op == "not":
        return ("not " if py else "!") + "(" + parts[0] + ")"
    if op == "if":
        test, yes, no = parts
        return f"({yes}) if ({test}) else ({no})" if py else f"({test}) ? ({yes}) : ({no})"
    joiner = f" {op} " if py else {"and": " && ", "or": " || "}[op]
    return joiner.join(f"({s})" for s in parts)


# Each row has two hand classifications. The rightmost field is an independent
# reason or witnesses. Only the source string is ever sent to the inspector.
_PAIRS = (
    ("number", "1 / 0", "T", "1 / 0", "X", "Positive infinity versus zero division."),
    ("number", "0 / 0", "F", "0 / 0", "X", "NaN versus zero division."),
    ("number", "-1 / (1 / 0)", "F", "-1 / (1 / 0)", "X", "Negative zero versus inner failure."),
    ("number", "-0.0", "F", "-0.0", "F", "Either zero sign is false."),
    ("number", "1e400", "T", "1e400", "T", "Positive binary64 infinity."),
    ("number", "1e400 - 1e400", "F", "1e400 - 1e400", "T", "NaN has different truth conversions."),
    ("number", "1e-400", "F", "1e-400", "F", "Underflows to binary64 zero."),
    ("number", "0.1 + 0.2 === 0.3", "F", "0.1 + 0.2 == 0.3", "F", "Unequal rounded binary64 values."),
    ("number", "3 / 8 === 0.375", "T", "3 / 8 == 0.375", "T", "Equal exact binary fractions."),
    ("number", "(1e400 - 1e400) === 0", "F", "(1e400 - 1e400) == 0", "F", "NaN is unequal to zero."),
    ("container", "[]", "T", "[]", "F", "Empty array versus empty list."),
    ("container", "{}", "T", "{}", "F", "Empty object versus empty dictionary."),
    ("container", "[false]", "T", "[False]", "T", "One element, independent of its truth."),
    ("container", "[] === []", "F", "[] == []", "T", "Distinct references versus structural equality."),
    ("container", "[][0]", "F", "[][0]", "X", "Absent property versus out of bounds."),
    ("container", "[0, 9][0]", "F", "[0, 9][0]", "F", "First component is zero."),
    ("container", "({x: 6}).x", "T", "{'x': 6}['x']", "T", "Known nonzero component."),
    ("container", "[null[0]]", "X", "[()[0]]", "X", "Element evaluation is mandatory."),
    ("container", "[north] && true", "T", "[north] and True", "T", "A single-element sequence is true."),
    ("open", "north[0] || true", "TX", "north[0] or True", "TX",
     "Normal paths are true. A list succeeds and null/None fails."),
    ("open", "north[0] && false", "FX", "north[0] and False", "FX",
     "Normal paths are false. A list succeeds and null/None fails."),
    ("open", "north === north", "TF", "north == north", "TF", "One and NaN witness both directions."),
    ("open", "north !== north", "FT", "north != north", "FT", "One and NaN witness both directions."),
    ("open", "north + 1 > north", "TF", "north + 1 > north", "TF",
     "Zero and positive infinity witness both directions."),
    ("open", "north && (1 / 0)", "FT", "north and (1 / 0)", "FX",
     "False skips the division. True reaches infinity or raises."),
    ("open", "north || (1 / 0)", "T", "north or (1 / 0)", "TX",
     "True skips the division. False reaches infinity or raises."),
    ("open", "north ? (0 / 0) : 0", "F", "(0 / 0) if north else 0", "FX",
     "The unselected arm is skipped. Zero and JS NaN are false."),
    ("open", "north ? west : null[0]", "TFX", "west if north else ()[0]", "TFX",
     "A true first name yields either truth value. A false first name fails."),
)

_PYTHON = (
    ("0 < 1 < 4", "T", "Both comparisons hold."),
    ("7 < 4 < ()[0]", "F", "First comparison suppresses the final operand."),
    ("-1 < 1 < ()[0]", "X", "First comparison requires the final operand."),
    ("2 < 3 < 1 < ()[0]", "F", "Second comparison suppresses the final operand."),
    ("0 < north < 0", "FX", "Both strict comparisons cannot hold. Zero is normal and None raises."),
    ("north == 0 == north", "TF", "Zero and one."),
    ("north == north == north", "TF", "Zero and NaN."),
    ("north is north is north", "T", "References to the same stable name are identical."),
    ("north is not north is west", "F", "First identity comparison fails."),
    ("north is north is not west", "TF", "A shared object and two different objects."),
    ("0 < 1 < north[0] or True", "TX", "The disjunction is true if normal. [2] succeeds and [] raises."),
    ("north[0] < 2 < 1", "FX", "The last comparison excludes success. [1] succeeds and [] raises."),
)

_ECMA = (
    ("[] ?? 0", "T", "The left operand is a non-nullish array."),
    ("null ?? []", "T", "The fallback is an array."),
    ("false ?? null[0]", "F", "False skips the fallback."),
    ("null ?? null[0]", "X", "The fallback requires a property of null."),
    ("void (1 / 0)", "F", "The operand yields infinity, then void yields undefined."),
    ("void null[0]", "X", "The operand raises before void can produce undefined."),
    ("(north ?? west) || true", "T", "Nullish selection and truth conversion are total here."),
    ("north ?? west", "FT", "A non-nullish first operand can be zero or one."),
    ("1n - 1n", "F", "BigInt zero is false."),
    ("+1n", "X", "Unary plus on a BigInt throws."),
)


def classify(outcomes):
    domain = set(outcomes)
    if not domain or not domain <= set("TFX"):
        raise ValueError("invalid outcome symbols")
    if domain == {"X"}:
        return "exception"
    if {"T", "F"} <= domain:
        return "both"
    return ("normal-" if "X" in domain else "") + ("true" if "T" in domain else "false")


@dataclass(frozen=True)
class Case:
    key: str
    model: str
    family: str
    file: str
    source: str
    span: tuple[int, int]
    outcomes: str
    label: str
    rationale: str


def _case(model, family, ext, expression, outcomes, rationale):
    py = ext == "py"
    prefix = ("# 列宽\ndef preview(north, west):\n    if " if py else
              "// 列宽\nfunction preview(north, west) {\n    if (")
    suffix = (":\n        return 1\n    return 0\n" if py else
              ") { return 1; }\n    return 0;\n}\n")
    start = len(prefix.encode())
    return Case(f"{model}-{ext}", model, family, "Panel." + ext, prefix + expression + suffix,
                (start, start + len(expression.encode())), outcomes, classify(outcomes), rationale)


def corpus():
    cases = []
    for i, (expr, table) in enumerate(_logic(), 1):
        actual = "".join(_abstract(expr, {"a": a, "b": b}) for a, b in product("FT", repeat=2))
        if actual != table:
            raise ValueError(f"truth table mismatch at row {i}")
        for ext in EXTENSIONS:
            cases.append(_case(f"logic-{i}", "logic", ext, _render(expr, ext == "py"), table,
                               "Only stable truth tests and a guaranteed exception. FF FT TF TT."))
    for i, (family, js, js_label, py, py_label, why) in enumerate(_PAIRS, 1):
        for ext in EXTENSIONS:
            expr, outcomes = (py, py_label) if ext == "py" else (js, js_label)
            cases.append(_case(f"pair-{i}", family, ext, expr, outcomes, why))
    for family, rows, extensions in (("chain", _PYTHON, ("py",)), ("ecma", _ECMA, EXTENSIONS[:-1])):
        for i, (expr, outcomes, why) in enumerate(rows, 1):
            for ext in extensions:
                cases.append(_case(f"{family}-{i}", family, ext, expr, outcomes, why))
    if len({(c.file, c.source, c.span) for c in cases}) != len(cases):
        raise ValueError("duplicate query")
    return cases


def manifest(cases):
    return json.dumps([asdict(c) for c in cases], sort_keys=True, separators=(",", ":"))


def digest(cases):
    return sha256(manifest(cases).encode()).hexdigest()


def _verified():
    cases = corpus()
    if digest(cases) != FROZEN:
        raise ValueError("frozen normal-path manifest changed")
    return cases


def grade(case, response):
    if not isinstance(response, dict):
        return "malformed"
    offset = response.get("byteOffset")
    if (not isinstance(offset, dict) or type(offset.get("start")) is not int
            or type(offset.get("end")) is not int or (offset["start"], offset["end"]) != case.span):
        return "misaligned"
    complete = response.get("complete")
    verdict = response.get("verdict")
    reasons = response.get("reasons")
    assumptions = response.get("assumptions")
    if (type(complete) is not bool or not isinstance(reasons, list)
            or not isinstance(assumptions, list)
            or any(not isinstance(item, str) or not item.strip() for item in assumptions)
            or bool(reasons) == complete):
        return "malformed"
    if not complete:
        if verdict != "unknown":
            return "malformed"
        return "abstained" if case.label in {"both", "exception"} else "unknown"
    if verdict not in VERDICTS.values():
        return "malformed"
    if case.label == "exception":
        return "vacuous"
    if case.label == "both":
        return "overclaim"
    if verdict != VERDICTS[case.label.removeprefix("normal-")]:
        return "wrong"
    if case.label.startswith("normal-"):
        if "normal evaluation" not in assumptions:
            return "missing-assumption"
        return "normal" if set(assumptions) == {"normal evaluation"} else "narrowed"
    return "exact" if not assumptions else "narrowed"


def capture(inspector):
    """Inject a public inspector class. No label or other case enters a snapshot."""
    records = []
    for case in _verified():
        record = dict(key=case.key)
        try:
            view = inspector({case.file: case.source})
            args = case.file, *case.span
            first = deepcopy(view.at(*args, facts="truth")["facts"]["truth"])
            repeat = view.at(*args, facts="truth")["facts"]["truth"]
            if json.dumps(first, sort_keys=True) != json.dumps(repeat, sort_keys=True):
                record["unstable"] = True
            record["response"] = first
        except Exception as exc:
            record["error"] = type(exc).__name__
        records.append(record)
    return dict(sha256=FROZEN, records=records)


def score(packet):
    """Score a saved, keyed packet. Missing responses remain in their original strata."""
    cases = _verified()
    if packet.get("sha256") != FROZEN:
        raise ValueError("different normal-path corpus")
    keys = {case.key for case in cases}
    by_key = {}
    for record in packet["records"]:
        key = record["key"]
        if key not in keys or key in by_key:
            raise ValueError("unexpected or duplicate case ID")
        by_key[key] = record

    totals = Counter()
    groups = {name: defaultdict(Counter) for name in ("label", "family", "language")}
    rows = []
    for case in cases:
        item = by_key.get(case.key, {"key": case.key})
        if "error" in item:
            status = "error"
        elif item.get("unstable"):
            status = "unstable"
        elif "response" not in item:
            status = "missing"
        else:
            status = grade(case, item["response"])
        totals[status] += 1
        language = case.file.rsplit(".", 1)[1]
        groups["label"][case.label][status] += 1
        groups["language"][language][status] += 1
        groups["family"][case.family][status] += 1
        rows.append(dict(item, label=case.label, status=status))
    return dict(sha256=FROZEN, models=len({case.model for case in cases}), positions=len(cases),
                totals=totals, groups=groups, records=rows)


def evaluate(inspector):
    return score(capture(inspector))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--inventory", action="store_true")
    action.add_argument("--grade", type=Path)
    args = parser.parse_args()
    if args.inventory:
        print(manifest(_verified()), end="")
    else:
        print(json.dumps(score(json.loads(args.grade.read_bytes())), indent=2, sort_keys=True))
