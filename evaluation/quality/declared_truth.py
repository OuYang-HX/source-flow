"""Pre-register primitive TypeScript contracts without executing any sample.

An independent finite quotient of primitive values suffices for all tests
below. Only the separate predict subcommand imports the analyzer.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


ASSUMPTION = "declared TypeScript types"
INPUTS = "4d9a3c315e667d7bb311ea4a6c517f2f914ea88a5ced956958ac7f52aaf47421"
LABELS = "135135deb52271cbdaced7b2a5794ddd2dcd470a43a63bfde8230c94a8adaddf"


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
            + "\n").encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


# Use disjoint symbols. Python's False == 0 must never merge these classes.
_ZERO = ("+0", "-0")
_NUMBER = (*_ZERO, "NaN", "one", "other-number")
_TEXT = ("empty", "label", "other-text")
_FALSY = {"false", *_ZERO, "NaN", "empty", "null", "undefined"}
_NULLISH = {"null", "undefined"}
_DOMAINS = (
    ("x: boolean", ("false", "true")),
    ("x: number", _NUMBER),
    ("x: string", _TEXT),
    ("x: true", ("true",)),
    ("x: false", ("false",)),
    ("x: 0", _ZERO),
    ("x: 1", ("one",)),
    ("x: ''", ("empty",)),
    ("x: 'label'", ("label",)),
    ("x: null", ("null",)),
    ("x: undefined", ("undefined",)),
    ("x: null | undefined", ("null", "undefined")),
    ("x: 0 | false | ''", (*_ZERO, "false", "empty")),
    ("x: 1 | true | 'label'", ("one", "true", "label")),
    ("x: 0 | 1 | null", (*_ZERO, "one", "null")),
    ("x: true | undefined", ("true", "undefined")),
    ("x?: 1", ("one", "undefined")),
    ("x?: false", ("false", "undefined")),
    ("x?: '' | 1", ("empty", "one", "undefined")),
    ("x?: 0 | null", (*_ZERO, "null", "undefined")),
)


def _choices(value):
    truth = value not in _FALSY
    absent = value in _NULLISH
    return {
        "x": truth,
        "!x": not truth,
        "x == null": absent,
        "x === null": value == "null",
        "x === undefined": value == "undefined",
        "x ?? true": True if absent else truth,
        "x ?? false": False if absent else truth,
        "x === false": value == "false",
        "x === 0": value in _ZERO,
        "x === ''": value == "empty",
        "x || true": True,
        "x && false": False,
    }


def _case(group, source, witnesses=(), *, basis="declared"):
    before, expr, after = source.split("§")
    before = "// 画板\n" + before
    start = len(before.encode())
    query = dict(source=before + expr + after + "\n", span=[start, start + len(expr.encode())],
                 line=before.count("\n") + 1)
    witnesses = list(witnesses)
    outcomes = {direction for _, direction in witnesses}
    if not outcomes:
        basis = "unsupported" if basis == "unsupported" else "empty"
    elif len(outcomes) == 2:
        basis = "mixed"
    verdict = "unknown"
    if len(outcomes) == 1:
        verdict = "always-true" if True in outcomes else "always-false"
    label = dict(group=group, basis=basis, verdict=verdict, witnesses=witnesses,
                 required=[ASSUMPTION] if basis == "declared" else [])
    return query, label


def _result(params, expr, prefix=""):
    return "function measure(" + params + ") {\n" + prefix + "  return §" + expr + "§;\n}"


def _values(group, param, domain, expr, *, prefix="", basis="declared"):
    return _case(group, _result(param, expr, prefix), [(v, _choices(v)[expr]) for v in domain], basis=basis)


def _declarations():
    for param, domain in _DOMAINS:
        for expr in ("x", "!x", "x == null", "x === null", "x === undefined", "x ?? true", "x ?? false"):
            yield _values("parameter", param, domain, expr)
    # Strict equality separates the different falsy values. Logical operators
    # do not apply the same fallback criterion as nullish coalescing.
    for i, expr in ((4, "x === false"), (5, "x === 0"), (7, "x === ''"),
                    (0, "x === false"), (1, "x === 0"), (2, "x === ''")):
        yield _values("identity", *_DOMAINS[i], expr)
    for expr in ("x === false", "x === 0", "x === ''"):
        yield _values("identity", *_DOMAINS[12], expr)
    for i in (12, 14, 16, 18):
        for expr in ("x || true", "x && false"):
            yield _values("logical", *_DOMAINS[i], expr, basis="independent")


def _branches():
    for i in (1, 2, 11, 12, 14, 15, 16, 18, 19):
        param, domain = _DOMAINS[i]
        for guard, rejected in (("!x", _FALSY), ("x == null", _NULLISH), ("x === null", {"null"})):
            survivors = [v for v in domain if v not in rejected]
            prefix = f"  if ({guard}) return false;\n"
            yield _values("early-return", param, survivors, "x", prefix=prefix,
                          basis="independent" if guard == "!x" else "declared")
    for predicate, survivors in (("x === false", ["false"]), ("x === 0", _ZERO), ("x === ''", ["empty"]),
                                  ("x === undefined", ["undefined"]), ("x != null", ["true", "false", *_ZERO, "empty"])):
        source = ("function measure(x?: false | true | 0 | '' | null) {\n"
                  f"  if ({predicate}) {{ return §x§; }}\n  return false;\n}}")
        yield _case("guard", source, [(v, v not in _FALSY) for v in survivors], basis="independent")


def _writes():
    # Values after the write are specified here, not recovered from syntax.
    for text, values in (("0", ("+0",)), ("1", ("one",)), ("null", ("null",)),
                         ("undefined", ("undefined",)), ("false", ("false",)), ("''", ("empty",))):
        param = "x: 0 | 1 | false | '' | null | undefined"
        yield _values("overwrite", param, values, "x", prefix=f"  x = {text};\n", basis="independent")
    for a, first in (("0", False), ("1", True)):
        for b, second in (("0", False), ("1", True)):
            code = ("  let width: 0 | 1;\n"
                    f"  if (wide) {{ width = {a}; }} else {{ width = {b}; }}\n")
            yield _case("join", _result("wide: boolean", "width", code),
                        [("true-arm", first), ("false-arm", second)], basis="independent")
    for guard, updated, truth in (("x", "false", False), ("!x", "true", True)):
        source = ("function measure(x: boolean) {\n"
                  f"  if ({guard}) {{ x = {updated}; return §x§; }}\n  return false;\n}}")
        yield _case("reassignment", source, [("after-write", truth)], basis="independent")
    for i in (12, 13, 15, 18):
        param, domain = _DOMAINS[i]
        yield _case("alias", _result(param, "label", "  const label = x;\n"),
                    [(v, v not in _FALSY) for v in domain])


def _controls():
    for expr, value in (("true", True), ("false", False), ("0", False), ("-0", False),
                        ("''", False), ("'label'", True), ("null", False), ("undefined", False),
                        ("0 / 0", False), ("1 / 0", True)):
        yield _case("literal", _result("", expr), [("closed", value)], basis="independent")
    for params, expr in (("x: any", "x"), ("x: unknown", "x"), ("x: any", "x ?? false"),
                         ("x: unknown", "x == null"), ("x: unknown", "x as true"),
                         ("x: 1 | undefined", "x!"), ("x: number", "x as 1"),
                         ("x: string & { badge: true }", "x"),
                         ("x: 1 & { badge: false }", "x"), ("x: never", "x"),
                         ("x: ForeignLabel", "x"), ("x: () => true", "x()"),
                         ("x: { active: true }", "x.active"), ("x: { active: true }", "x['active']"),
                         ("x: boolean", "x = true"), ("x: number", "++x"),
                         ("x: boolean, run: () => true", "x && run()"),
                         ("x: boolean, run: () => true", "x ? run() : true")):
        yield _case("boundary", _result(params, expr), basis="unsupported")
    for source in (
        "function measure() { return §x§; let x: true = true; }",
        "function measure() { const x: true = §x§; return x; }",
        "function measure(x: true) { { return §x§; const x: false = false; } }",
        "function measure(wide: boolean) { let x: 1; if (wide) x = 1; return §x§; }",
        "function measure(x: 1) { let x: 1 = 1; return §x§; }",
        "function measure(x: boolean) { return §x§",
        "function measure(x: true | ) { return §x§; }",
    ):
        yield _case("source-control", source, basis="unsupported")
    yield _case("shadowed-undefined", _result("undefined: 1, x: 1 | undefined", "x === undefined"),
                [("one", True), ("undefined", False)])


def freeze():
    pairs = [*_declarations(), *_branches(), *_writes(), *_controls()]
    inputs, labels = [], []
    for i, (query, label) in enumerate(sorted(pairs, key=lambda pair: digest(pair[0])), 1):
        lang, file = ("typescript", "Page.ts") if i % 2 else ("tsx", "Page.tsx")
        inputs.append(dict(id=i, language=lang, file=file, **query))
        labels.append(dict(id=i, **label))
    return inputs, labels


def summary(inputs, labels):
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(inputs),
                distinct=len({(q["source"], *q["span"]) for q in inputs}),
                groups=Counter(label["group"] for label in labels),
                basis=Counter(label["basis"] for label in labels),
                directions=Counter(f"{label['basis']}/{label['verdict']}" for label in labels),
                languages=Counter(f"{q['language']}/{label['basis']}" for q, label in zip(inputs, labels, strict=True)))


def _query(inputs, inspector):
    rows = []
    for query in inputs:
        file = query["file"]
        try:
            answer = inspector({file: query["source"]}).at(file, *query["span"], facts="declared_truth")
            answer = json.loads(encode(answer))
        except Exception as exc:
            answer = {"exception": type(exc).__name__}
        rows.append(dict(id=query["id"], answer=answer))
    return dict(inputs=digest(inputs), rows=rows)


def _located(obj, query):
    offset = obj.get("byteOffset")
    if not isinstance(offset, dict):
        return False
    span = [offset.get(k) for k in ("start", "end")]
    return all(type(x) is int for x in span) and span == query["span"]


def project(query, label, answer):
    if not isinstance(answer, dict):
        return "invalid"
    if "exception" in answer:
        return "exception"
    if (answer.get("file") != query["file"] or answer.get("language") != query["language"]
            or type(answer.get("line")) is not int or answer["line"] != query["line"]
            or not _located(answer, query)):
        return "misplaced"
    facts = answer.get("facts")
    if not isinstance(facts, dict) or not isinstance(facts.get("declared_truth"), dict):
        return "invalid"
    fact = facts["declared_truth"]
    if not _located(fact, query):
        return "misplaced"
    actual, assumptions, reasons = (fact.get(k) for k in ("verdict", "assumptions", "reasons"))
    for items in (assumptions, reasons):
        if not isinstance(items, list) or any(not isinstance(x, str) or not x.strip() for x in items):
            return "invalid"
    if fact.get("complete") is False:
        if actual != "unknown" or not reasons:
            return "invalid"
        return "protected" if label["verdict"] == "unknown" else "unresolved"
    if fact.get("complete") is not True or actual not in ("always-true", "always-false") or reasons:
        return "invalid"
    basis = label["basis"]
    if basis in {"mixed", "empty", "unsupported"}:
        return {"mixed": "false-constant", "empty": "empty-direction", "unsupported": "unsupported-direction"}[basis]
    if actual != label["verdict"]:
        return "wrong-direction"
    if not set(label["required"]).issubset(assumptions):
        return "missing-assumption"
    if set(assumptions) != set(label["required"]):
        return "extra-assumptions"
    return basis


def score(inputs, labels, predictions):
    if (digest(inputs), digest(labels), predictions.get("inputs")) != (INPUTS, LABELS, INPUTS):
        raise ValueError("changed experiment")
    rows = []
    for query, label, item in zip(inputs, labels, predictions["rows"], strict=True):
        if type(item["id"]) is not int or query["id"] != item["id"] or query["id"] != label["id"]:
            raise ValueError("missing or reordered prediction")
        outcome = project(query, label, item["answer"])
        rows.append(dict(id=query["id"], language=query["language"], basis=label["basis"], group=label["group"],
                         outcome=outcome))
    return dict(inputs=INPUTS, labels=LABELS, predictions=digest(predictions), rows=rows,
                totals=Counter(f"{row['language']}/{row['basis']}/{row['outcome']}" for row in rows))


def _save(path, data):
    with path.open("xb") as target:
        target.write(encode(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, options in (("freeze", "inputs labels"), ("predict", "inputs predictions"),
                             ("score", "inputs labels predictions out")):
        command = commands.add_parser(command)
        for flag in options.split():
            command.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        inputs, labels = freeze()
        if (digest(inputs), digest(labels)) != (INPUTS, LABELS):
            raise ValueError("changed registration")
        _save(args.inputs, inputs)
        _save(args.labels, labels)
        print(encode(summary(inputs, labels)).decode(), end="")
        return
    inputs = json.loads(args.inputs.read_bytes())
    if digest(inputs) != INPUTS:
        raise ValueError("unexpected inputs")
    if args.command == "predict":
        from jstring import Inspector
        _save(args.predictions, _query(inputs, Inspector))
    else:
        labels = json.loads(args.labels.read_bytes())
        predictions = json.loads(args.predictions.read_bytes())
        _save(args.out, score(inputs, labels, predictions))


if __name__ == "__main__":
    main()
