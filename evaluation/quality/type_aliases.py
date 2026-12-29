"""Independent TypeScript type alias and narrowing registration.

Only predict can load Inspector. All other commands consume data or construct
inert source strings from finite sets of primitive equivalence classes.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from textwrap import indent

from evaluation.quality.declared_truth import (
    ASSUMPTION, _query, _save, digest, encode, project, summary,
)


INPUTS = "941002ef2ebf94cd03a54c726e389e2322c750580186caeb8fc7432c693c249b"
LABELS = "b90a4d0ea627fbc5d8f37af32e8d82edd95dbbee7140b1e296441f5e3ab9c46d"
CHAIN_LIMIT = 16

# Tokens stand for equivalence classes under all predicates below. In
# particular neither numeric zero compares strictly equal to false.
_ZEROS = ("+0", "-0")
_NUMERIC = (*_ZEROS, "nan", "seven", "remaining-number")
_STRINGS = ("blank", "ink", "remaining-string")
_BOOLEAN = ("yes", "no")
_NULLISH = ("null", "undefined")
_ERASED = (*_NUMERIC, *_STRINGS, *_BOOLEAN, *_NULLISH, "0n", "remaining-truthy")
_TRUTHY = frozenset({"seven", "remaining-number", "ink", "remaining-string", "yes", "remaining-truthy"})
_FALSY = frozenset(_ERASED) - _TRUTHY
_TEST = {
    "chip": _TRUTHY,
    "!chip": _FALSY,
    "chip ? false : true": _FALSY,
    "chip == null": set(_NULLISH),
    "chip != null": set(_ERASED) - set(_NULLISH),
    "chip === undefined": {"undefined"},
    "chip === null": {"null"},
    "chip === 0": set(_ZEROS),
    "chip === ''": {"blank"},
    "chip === false": {"no"},
    "chip === 'ink'": {"ink"},
    "typeof chip === 'number'": set(_NUMERIC),
    "typeof chip === 'string'": set(_STRINGS),
    "typeof chip === 'boolean'": set(_BOOLEAN),
    "chip ?? true": _TRUTHY.union(_NULLISH),
    "chip ?? false": _TRUTHY,
}
_LITERALS = {"'ink'": "ink", "true": "yes", "0": "+0", "false": "no", "''": "blank", "null": "null"}
_DIM = ("0 | false | ''", (*_ZEROS, "no", "blank"))
_LIT = ("7 | true | 'ink'", ("seven", "yes", "ink"))
_PALE = ("null | undefined", _NULLISH)
_PALETTE = (
    _DIM, _LIT, _PALE,
    ("null | 'ink'", ("null", "ink")),
    ("boolean | 'ink'", (*_BOOLEAN, "ink")),
    ("0 | undefined | 'ink'", (*_ZEROS, "undefined", "ink")),
    ("number | false", (*_NUMERIC, "no")),
    ("string | 7", (*_STRINGS, "seven")),
    ("string | number | boolean", (*_STRINGS, *_NUMERIC, *_BOOLEAN)),
    ("false | null | 0 | undefined", ("no", "null", *_ZEROS, "undefined")),
)


def _skip(test):
    """A return in the matching arm excludes those values at the query."""
    return f"if ({test}) return false;", _TEST[test], None


def _write(literal, test=None):
    prefix = f"if ({test}) " if test else ""
    return prefix + f"chip = {literal};", _TEST[test] if test else _ERASED, _LITERALS[literal]


def _run(domain, path, test):
    reached, excluded = [], []
    for token in domain:
        value = token
        for _, match, target in path:
            if value in match:
                value = target
                if value is None:
                    break
        if value is None:
            excluded.append(token)
        else:
            reached.append([token, value, value in _TEST[test]])
    return reached, excluded


def _position(marked):
    before, selection, after = marked.split("§")
    before = "// 色卡\r\n" + before
    start = len(before.encode())
    return dict(source=before + selection + after + "\n", span=[start, start + len(selection.encode())],
                line=1 + before.count("\n"))


def _control(group, marked, depth=None):
    return _position(marked), dict(group=group, basis="unsupported", verdict="unknown",
                                  witnesses=[], excluded=[], erased=[], required=[], depth=depth)


def _probe(group, spec, test="chip", *, aliases=None, path=(), optional=False,
           snapshot="", depth=None, branch=None, nested=False):
    members, domain = spec
    definitions = aliases or f"type Cell = {members};"
    parameter = "chip?: Cell" if optional else "chip: Cell"
    body = "".join(f"  {step}\n" for step, _, _ in path)
    # A snapshot is taken after the simulated transfers, and later writes to
    # the original slot have no effect on that primitive copy.
    if snapshot:
        body += f"  {snapshot}\n"
    expression = test.replace("chip", "sample") if snapshot else test
    selected = f"return §{expression}§;"
    if branch:
        selected = f"if ({branch}) {{ {selected} }}\n  return false;"
        path = (*path, ("", set(_ERASED) - _TEST[branch], None))
    marked = f"{definitions}\nfunction paint({parameter}) {{\n{body}  {selected}\n}}"
    if nested:
        marked = "function swatches() {\n" + indent(marked, "  ") + "\n  return paint;\n}"
    if depth is not None and depth > CHAIN_LIMIT:
        return _control("over-depth", marked, depth)
    if optional and "undefined" not in domain:
        domain = (*domain, "undefined")
    reached, excluded = _run(domain, path, test)
    erased, _ = _run(_ERASED, path, test)
    outcomes = {row[-1] for row in reached}
    if not outcomes:
        basis = "empty"
    elif len(outcomes) == 2:
        basis = "mixed"
    elif {row[-1] for row in erased} == outcomes:
        basis = "independent"
    else:
        basis = "declared"
    direction = "unknown"
    if len(outcomes) == 1:
        direction = "always-true" if True in outcomes else "always-false"
    return _position(marked), dict(group=group, basis=basis, verdict=direction,
                                   witnesses=reached, excluded=excluded, erased=erased, depth=depth,
                                   required=[ASSUMPTION] if basis == "declared" else [])


def _bindings():
    for spec in _PALETTE:
        for expr in ("chip", "chip ? false : true", "chip == null", "chip ?? true"):
            yield _probe("union", spec, expr)
    for spec in (_DIM, _LIT, _PALE, _PALETTE[3], _PALETTE[6]):
        for expr in ("chip", "chip === undefined", "chip ?? true"):
            yield _probe("optional", spec, expr, optional=True)
        yield _probe("optional", spec, optional=True, path=(_skip("chip === undefined"),))
    for depth in (*range(2, 9), 16, 17, 18):
        names = ["Cell", *(f"Tone{i}" for i in range(1, depth))]
        for spec in (_DIM, _LIT):
            declarations = [f"type {left} = {right};" for left, right in zip(names, names[1:])]
            declarations.append(f"type {names[-1]} = {spec[0]};")
            if spec == _LIT:
                declarations.reverse()
            yield _probe("chain", spec, aliases="\n".join(declarations), depth=depth)
    for spec in (_DIM, _LIT, _PALE, _PALETTE[4]):
        yield _probe("local-copy", spec, snapshot="type Local = Cell; const sample: Local = chip;")
        yield _probe("namespaces", spec, aliases=f"const Cell = 0;\ntype Cell = {spec[0]};")
        definitions = f"type Tone = {spec[0]};\ntype Cell = Tone | undefined;"
        optional = (definitions, tuple(dict.fromkeys((*spec[1], "undefined"))))
        for guard in ("chip != null", "chip === undefined"):
            yield _probe("local-chain", optional, aliases=definitions, branch=guard, nested=True, depth=2)
    for spec, tests in (
        (_DIM, ("chip === false", "chip === 0", "chip === ''")),
        (_LIT, ("chip === 'ink'", "typeof chip === 'number'", "typeof chip === 'string'")),
        (_PALE, ("chip === undefined", "chip === null")),
    ):
        for test in tests:
            yield _probe("identity", spec, test)


def _branches():
    for spec in (_DIM, _LIT, _PALE, _PALETTE[3], _PALETTE[5], _PALETTE[9]):
        for guard in ("chip == null", "chip != null"):
            yield _probe("inside-branch", spec, branch=guard)
    # Disjoint and overlapping aliases plus primitive and literal alternatives.
    for left, right in (
        (_LIT, _PALE), (_DIM, _PALE), (_DIM, _LIT), (_PALETTE[3], _PALETTE[5]),
        (_PALETTE[6], _PALETTE[7]), (_PALETTE[4], _PALE),
    ):
        declarations = f"type Warm = {left[0]};\ntype Cool = {right[0]};\ntype Cell = Warm | Cool;"
        union = tuple(dict.fromkeys((*left[1], *right[1])))
        for guard, test in (
            ("chip == null", "chip"), ("chip != null", "chip ?? true"),
            ("chip", "chip == null"), ("!chip", "chip"),
            ("typeof chip === 'number'", "chip"), ("typeof chip === 'string'", "chip"),
            ("typeof chip === 'boolean'", "chip ? false : true"),
        ):
            yield _probe("joined", ("", union), test, aliases=declarations, path=(_skip(guard),))
    for spec in (_LIT, _DIM, _PALE, _PALETTE[3], _PALETTE[5]):
        for guard, test in (("chip", "chip"), ("!chip", "chip ? false : true")):
            yield _probe("reachability", spec, test, path=(_skip(guard),))
    for spec, first, second in (
        (_PALETTE[5], "chip === undefined", "chip === 0"),
        (_PALETTE[5], "chip === 'ink'", "chip == null"),
        (_PALETTE[8], "typeof chip === 'number'", "typeof chip === 'string'"),
        (_PALETTE[9], "chip === false", "chip === 0"),
    ):
        yield _probe("two-guards", spec, path=(_skip(first), _skip(second)))


def _updates():
    for spec, literal in ((_PALETTE[3], "'ink'"), (_PALETTE[5], "0"),
                          (_PALETTE[4], "false"), (_PALETTE[6], "0")):
        for guard in ("chip", "!chip"):
            path = (_skip(guard),)
            yield _probe("overwrite", spec, path=(*path, _write(literal)))
            yield _probe("saved-value", spec, path=path, snapshot=f"const sample = chip; chip = {literal};")
    for spec, test, literal in (
        (_PALETTE[3], "chip === null", "'ink'"),
        (_PALETTE[5], "chip == null", "'ink'"),
        (_PALETTE[5], "chip === 'ink'", "0"),
        (_PALETTE[4], "chip === false", "true"),
        (_PALETTE[6], "typeof chip === 'number'", "false"),
        (_PALETTE[9], "chip == null", "0"),
    ):
        for expression in ("chip", "chip == null"):
            yield _probe("conditional-write", spec, expression, path=(_write(literal, test),))
    for spec, first, last in ((_PALETTE[3], "null", "'ink'"), (_PALETTE[5], "'ink'", "0"),
                              (_PALETTE[4], "true", "false"), (_PALETTE[4], "false", "true")):
        yield _probe("two-writes", spec, path=(_write(first), _write(last)))


def _controls():
    for group, declarations in (
        ("unresolved", "type Cell = RemoteShade;"),
        ("unresolved", "type Cell = Outside.Tone;"),
        ("cycle", "type Cell = Cell;"),
        ("cycle", "type Tint = Cell;\ntype Cell = Tint;"),
        ("cycle", "type Cell = Tint | true;\ntype Tint = Cell;"),
        ("ambiguous", "type Cell = 7;\ntype Cell = false;"),
        ("ambiguous", "type Cell = 0;\ninterface Cell { tint: string }"),
        ("unsupported-type", "type Cell = unknown;"),
        ("unsupported-type", "type Cell = any;"),
        ("unsupported-type", "type Cell = true | any;"),
    ):
        yield _control(group, declarations + "\nfunction paint(chip: Cell) { return §chip§; }")
    for declarations, code in (
        ("type Cell = 7;", "function paint<Cell>(chip: Cell) { return §chip§; }"),
        ("type Cell = false;", "function paint() { type Cell = Ghost; let nib: Cell; return §nib§; }"),
        ("type Cell = true;", "function paint() { const nib: Cell = §nib§; return nib; }"),
        ("type Cell = 'ink';", "function paint() { return §nib§; const nib: Cell = 'ink'; }"),
        ("type Cell = 7;", "function paint() { let nib: Cell; return §nib§; }"),
        ("type Cell = true;", "function paint(open: boolean) { let nib: Cell; if (open) nib = true; return §nib§; }"),
        ("type Cell = 0;", "function paint(chip: Cell) { { return §chip§; let chip = 'ink'; } }"),
    ):
        yield _control("scope", f"{declarations}\n{code}")


def freeze():
    pairs = [*_bindings(), *_branches(), *_updates(), *_controls()]
    pairs.sort(key=lambda pair: (pair[1]["group"], digest(pair[0])))
    inputs, labels = [], []
    for i, (query, label) in enumerate(pairs, 1):
        lang, file = ("typescript", "Palette.ts") if i % 2 else ("tsx", "Palette.tsx")
        inputs.append(dict(id=i, language=lang, file=file, **query))
        labels.append(dict(id=i, **label))
    if len({(q["source"], *q["span"]) for q in inputs}) != len(pairs):
        raise ValueError("duplicate selector")
    return inputs, labels


def score(inputs, labels, predictions):
    if (digest(inputs), digest(labels), predictions.get("inputs")) != (INPUTS, LABELS, INPUTS):
        raise ValueError("changed experiment")
    rows = []
    for query, label, item in zip(inputs, labels, predictions["rows"], strict=True):
        if type(item["id"]) is not int or query["id"] != label["id"] or query["id"] != item["id"]:
            raise ValueError("missing or reordered prediction")
        outcome = project(query, label, item["answer"])
        rows.append(dict(id=query["id"], language=query["language"], basis=label["basis"], group=label["group"],
                         outcome=outcome))
    return dict(inputs=INPUTS, labels=LABELS, predictions=digest(predictions), rows=rows,
                totals=Counter(f"{row['language']}/{row['basis']}/{row['outcome']}" for row in rows))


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
