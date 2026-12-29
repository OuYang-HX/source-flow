"""Hand-labelled caller-specific scalar values on closed classroom snapshots."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from math import ceil
from statistics import median
from time import perf_counter_ns
from typing import NamedTuple


EXTENSIONS = ("java", "py", "js", "ts", "tsx", "ets", "go", "rs", "c", "cpp")
MODULES = {"js", "ts", "tsx", "ets"}


class Site(NamedTuple):
    file: str
    start: int
    end: int


Chain = tuple[Site, ...]


@dataclass
class Case:
    name: str
    extension: str
    sources: dict[str, str]
    seed: Site
    expected: tuple[tuple[Chain, bool | int | None], ...]
    uncertain: tuple[Chain, ...]
    unrelated: tuple[Chain, ...]
    boundary: str


def _mark(key, text):
    return f"«{key}»{text}«/»"


def _build(name, ext, sources, expected, *, uncertain=(), unrelated=(), boundary=""):
    """One non-overlapping tag per call expression and selected identifier."""
    plain, sites = {}, {}
    for file, source in sources.items():
        start = offset = 0
        pieces = []
        for tag in re.finditer(r"«(\w+)»([^«»]+)«/»", source):
            key, text = tag.groups()
            if key in sites:
                raise ValueError("duplicate label")
            prefix = source[start:tag.start()]
            offset += len(prefix.encode())
            sites[key] = Site(file, offset, offset + len(text.encode()))
            offset = sites[key].end
            pieces.extend((prefix, text))
            start = tag.end()
        plain[file] = "".join(pieces) + source[start:]
        if "«" in plain[file] or "»" in plain[file]:
            raise ValueError("bad label")

    def chain(keys):
        return tuple(sites[key] for key in keys.split())

    labels = (*expected, *uncertain, *unrelated)
    if {"seed"} | {key for keys in labels for key in keys.split()} != set(sites):
        raise ValueError("unlabelled call")
    return Case(name, ext, plain, sites["seed"],
                tuple((chain(keys), value) for keys, value in expected.items()),
                tuple(map(chain, uncertain)), tuple(map(chain, unrelated)), boundary)


def _file(ext, body, owner="Grid", imports=""):
    prefix = ("#" if ext == "py" else "//") + " 布局\n"
    if ext == "java":
        body = f"class {owner} {{\n{body}}}\n"
    if ext == "go":
        prefix += "package " + ("tiles" if owner == "Tiles" else "ui") + "\n"
    return prefix + imports + body


def _function(ext, name, params, result, steps=(), *, boolean=False, export=False, callback=False):
    integer = {"rs": "i32", "ts": "number", "tsx": "number", "ets": "number"}.get(ext, "int")
    logical = "boolean" if ext in MODULES | {"java"} else "int" if ext == "c" else "bool"
    returns = logical if boolean else integer
    param, header = {
        "java": ("int {}", "static {t} {f}({p})"),
        "py": ("{}", "def {f}({p})"),
        "js": ("{}", "function {f}({p})"),
        "go": ("{} int", "func {f}({p}) {t}"),
        "rs": ("{}: i32", "fn {f}({p}) -> {t}"),
        "c": ("int {}", "{t} {f}({p})"),
        "cpp": ("int {}", "{t} {f}({p})"),
    }.get(ext, ("{}: number", "function {f}({p}): {t}"))
    arguments = ", ".join(param.format(p) for p in params)
    if not params and ext == "c":
        arguments = "void"
    if callback:
        arguments = {"py": "size", "js": "size", "go": "size func(int, int) int"}.get(
            ext, "size: (a: number, b: number) => number")
    prefix = "export " if export and ext in MODULES else ""
    head = prefix + header.format(t=returns, f=name, p=arguments)
    semi = "" if ext in ("py", "go") else ";"
    lines = []
    for op, key, expression in steps:
        if op in ("let", "bool"):
            kind = logical if op == "bool" else integer
            declaration = {"py": "", "js": "let ", "go": "", "rs": "let mut ",
                           "ts": "let ", "tsx": "let ", "ets": "let "}.get(ext, kind + " ")
            assign = " := " if ext == "go" else " = "
            lines.append(declaration + key + assign + expression + semi)
        else:
            if ext == "py":
                lines.append(f"if {key}:\n        {expression}")
            else:
                test = key if ext in ("go", "rs") else f"({key})"
                lines.append(f"if {test} {{ {expression}{semi} }}")
    lines.append("return " + result + semi)
    body = "\n    ".join(lines)
    return head + (":\n    " + body if ext == "py" else " {\n    " + body + "\n}") + "\n"


def examples(ext):
    path = "Grid." + ext

    def local(label, code, expected, **options):
        return _build(label, ext, {path: _file(ext, code)}, expected, **options)

    def size(read="width", steps=(("let", "width", "tile * 10 + pad"),), **options):
        return _function(ext, "size", ("tile", "pad"), _mark("seed", read), steps, **options)

    def entry(expression, name="preview", **options):
        return _function(ext, name, (), expression, **options)

    def pair(a, b):
        return entry(_mark("first", a) + " + " + _mark("second", b))

    # None is a proved earlier return on this exact chain, not an unknown.
    yield local("ordered_pair", size() + pair("size(1, 4)", "size(4, 1)"),
                {"first": 14, "second": 41})
    yield local("same_value", size("gap", (("let", "gap", "pad - tile"),))
                + pair("size(1, 3)", "size(4, 6)"), {"first": 2, "second": 2})
    yield local("direct_parameter", size("pad", ()) + pair("size(2, 8)", "size(7, 4)"),
                {"first": 8, "second": 4})
    guarded = size("tile", (("if", "tile != 2", "return 0"),))
    yield local("early_exit", guarded + pair("size(1, 4)", "size(2, 6)"),
                {"first": None, "second": 2})
    yield local("no_visit", guarded + pair("size(1, 4)", "size(3, 6)"),
                {"first": None, "second": None})
    branch = size("width", (("let", "width", "tile + pad"),
                            ("if", "tile > pad", "width = tile - pad")))
    yield local("branch_write", branch + pair("size(2, 5)", "size(5, 2)"),
                {"first": 7, "second": 3})
    if ext != "c":
        flag = size("small", (("bool", "small", "tile < pad"),), boolean=True)
        small = entry(_mark("first", "size(2, 5)"), "smallRow", boolean=True)
        large = entry(_mark("second", "size(5, 2)"), "largeRow", boolean=True)
        yield local("boolean_result", flag + small + large, {"first": True, "second": False})

    def wrapper(expression, steps=()):
        return _function(ext, "row", ("left", "right"), _mark("near", expression), steps)

    swapped = wrapper("size(right, left)")
    yield local("swap", size() + swapped + pair("row(1, 2)", "row(3, 4)"),
                {"near first": 21, "near second": 43})
    copied = wrapper("size(gap, left)", (("let", "unit", "right + 1"), ("let", "gap", "unit")))
    yield local("forward_copies", size() + copied + pair("row(1, 2)", "row(3, 4)"),
                {"near first": 31, "near second": 53})
    frame = _function(ext, "frame", ("top", "side"), _mark("middle", "row(top + 1, side + 2)"))
    yield local("three_levels", size() + swapped + frame + pair("frame(1, 3)", "frame(5, 2)"),
                {"near middle first": 52, "near middle second": 46})
    twin = _function(ext, "row", ("left", "right"),
                     _mark("near", "size(left, right)") + " + " + _mark("reverse", "size(right, left)"))
    yield local("fan_out", size() + twin + pair("row(1, 2)", "row(4, 6)"),
                {"near first": 12, "reverse first": 21, "near second": 46, "reverse second": 64})
    known = entry(_mark("fixed", "size(3, 0)"))
    yield local("missing_caller", size(), {}, boundary="missing")
    yield local("open_chain", size() + swapped + known, {"fixed": 30},
                uncertain=("near",), boundary="missing")
    recursive = size("tile", (("if", "pad > 0", "return " + _mark("again", "size(tile + 1, pad - 1)")),))
    yield local("cycle", recursive + known, {"fixed": 3}, uncertain=("again",), boundary="cycle")

    if ext in ("py", "js", "ts", "tsx", "go"):
        dynamic = _function(ext, "draw", (), _mark("maybe", "size(6, 5)"), callback=True)
        yield local("dynamic", size() + known + dynamic, {"fixed": 30},
                    uncertain=("maybe",), boundary="dynamic")
    if ext in ("js", "py"):
        opaque = entry(_mark("opaque", "size(theme, 4)"), "other")
        yield local("external_argument", size() + known + opaque, {"fixed": 30},
                    uncertain=("opaque",), boundary="external")
    if ext == "java":
        overload = "static long size(long tile, long pad) { return tile + pad; }\n"
        other = "static long other() { return " + _mark("alt", "size(2L, 5L)") + "; }\n"
        yield local("overload", size() + overload + known + other, {"fixed": 30}, unrelated=("alt",))

    if ext not in MODULES | {"java", "go", "py"}:
        return
    for alias in (False, True):
        if alias and ext in ("java", "go"):
            continue
        name = "measure" if alias else "size"
        imports = ""
        if ext == "java":
            name = "Grid.size"
        elif ext == "py":
            imports = "from Grid import size" + (" as measure" if alias else "") + "\n"
        elif ext in MODULES:
            imports = "import { size" + (" as measure" if alias else "") + " } from './Grid';\n"
        wrong = _function(ext, "size", ("tile", "pad"), "pad", export=True)
        wrong += entry(_mark("other", "size(8, 7)"), "draw")
        files = {
            path: _file(ext, size(export=True)),
            "Page." + ext: _file(ext, entry(_mark("real", name + "(3, 6)")), "Page", imports),
            ("tiles/" if ext == "go" else "") + "Tiles." + ext: _file(ext, wrong, "Tiles"),
        }
        yield _build("alias" if alias else "other_owner", ext, files, {"real": 36}, unrelated=("other",))


def corpus():
    return [case for ext in EXTENSIONS for case in examples(ext)]


def fingerprint(cases):
    rows = json.dumps([asdict(c) for c in cases], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(rows.encode()).hexdigest()


def _span(offset):
    start, end = offset["start"], offset["end"]
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise ValueError("invalid byteOffset")
    return start, end


def _scalar(value):
    if type(value) not in (bool, int):
        raise ValueError("unsupported scalar")
    return type(value).__name__, value


def _complete(row):
    flag, reasons = row["complete"], row["reasons"]
    if type(flag) is not bool or not isinstance(reasons, list) or bool(reasons) == flag:
        raise ValueError("inconsistent completion status")
    return flag


def _proofs(report, seed):
    """Decode results without any access to labels or expected values."""
    if report["scope"] != "snapshot-direct" or _span(report["byteOffset"]) != seed[1:]:
        raise ValueError("incorrect scope or position")
    complete = _complete(report)
    proofs, partial = {}, set()
    for row in report["contexts"]:
        chain = tuple(Site(site["file"], *_span(site["byteOffset"])) for site in row["calls"])
        if not _complete(row):
            if row["mayReach"] is not None or "value" in row:
                raise ValueError("assertion on incomplete context")
            partial.add(chain)
            continue
        if not chain or type(row["mayReach"]) is not bool:
            raise ValueError("missing context evidence")
        if row["mayReach"]:
            value = _scalar(row["value"])
        else:
            if "value" in row:
                raise ValueError("value on excluded chain")
            value = None
        if chain in proofs and proofs[chain] != value:
            raise ValueError("conflicting chain assertions")
        proofs[chain] = value
    if complete and partial or partial & proofs.keys():
        raise ValueError("contradictory completion status")
    return complete, proofs, partial


def _reference(case):
    return {chain: None if value is None else _scalar(value) for chain, value in case.expected}


def chain_score(case, proofs, partial):
    expected = _reference(case)
    result = Counter(assertions=len(proofs), unknownRows=len(partial))
    for chain, value in expected.items():
        kind = "excluded" if value is None else "reachable"
        result[kind] += 1
        if chain not in proofs:
            result[kind + "Missing"] += 1
        elif proofs[chain] != value:
            result[kind + "Wrong"] += 1
        else:
            result[kind + "Correct"] += 1
    extras = proofs.keys() - expected.keys()
    result.update(uncertain=len(case.uncertain), unrelated=len(case.unrelated),
                  uncertainClaims=len(extras.intersection(case.uncertain)),
                  unrelatedClaims=len(extras.intersection(case.unrelated)),
                  outside=len(extras.difference(case.uncertain, case.unrelated)),
                  partialOutside=len(partial.difference(expected, case.uncertain)))
    return result


def _timing(times):
    if not times:
        return {"queries": 0}
    return {"queries": len(times), "medianUs": round(median(times) / 1000, 2),
            "p95Us": round(sorted(times)[ceil(len(times) * 0.95) - 1] / 1000, 2)}


def evaluate(fact, cases=None):
    from jstring import Inspector

    if fact not in ("state", "contexts"):
        raise ValueError(fact)
    if cases is None:
        cases = corpus()
    total = defaultdict(Counter)
    groups = {key: defaultdict(lambda: defaultdict(Counter)) for key in ("name", "extension", "boundary")}
    cold, warm, rows, diagnostics = [], [], [], Counter()
    for case in cases:
        file, start, end = case.seed
        complete, proofs, partial, values = False, {}, set(), set()
        error, reasons = None, []
        try:
            a = perf_counter_ns()
            inspector = Inspector(case.sources)
            answer = inspector.at(file, start, end, facts=fact)
            b = perf_counter_ns()
            repeat = inspector.at(file, start, end, facts=fact)
            c = perf_counter_ns()
            cold.append(b - a)
            warm.append(c - b)
            if answer != repeat or _span(answer["byteOffset"]) != (start, end):
                raise ValueError("wrong position or unstable query")
            report = answer["facts"][fact]
            reasons = report["reasons"]
            if fact == "contexts":
                complete, proofs, partial = _proofs(report, case.seed)
                values = {v for v in proofs.values() if v is not None}
            elif _complete(report):
                raw = report["value"]
                values = {_scalar(v) for v in (raw if isinstance(raw, list) else [raw])}
                complete = bool(values)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        if error or reasons:
            diagnostics[error or str(reasons)] += 1

        closed = not case.boundary
        expected = _reference(case)
        unique = {v for v in expected.values() if v is not None}
        roots = Counter(total=1, closed=int(closed), open=int(not closed), errors=int(bool(error)),
                        incomplete=int(not complete and not error))
        scores = {"roots": roots}
        if fact == "contexts":
            roots.update(openClaimedComplete=int(not closed and complete),
                         closedReportedUnknown=int(closed and not complete and not error),
                         exactClosed=int(closed and complete and proofs == expected),
                         exactKnownWithEvidence=int(bool(expected) and proofs == expected))
            scores["chains"] = chain_score(case, proofs, partial)
        if closed and unique:
            scores["values"] = Counter(eligible=1, exact=int(complete and unique == values),
                                       unmatched=int(complete and unique != values),
                                       unknown=int(not complete and not error), errors=int(bool(error)))
        elif closed:
            roots.update(allExcluded=1, valueWithoutVisit=int(bool(values)))
        else:
            roots.update(openWithValues=int(bool(values)))
        for group in (total, *(by[getattr(case, k) or "closed"] for k, by in groups.items())):
            for part, counts in scores.items():
                group[part].update(counts)
        rows.append({"name": case.name, "extension": case.extension, "seed": case.seed,
                     "boundary": case.boundary, "expected": list(expected.items()),
                     "uncertain": case.uncertain, "unrelated": case.unrelated,
                     "complete": complete, "reasons": reasons, "error": error,
                     "values": sorted(values), "proofs": sorted(proofs.items()),
                     "partial": sorted(partial)})
    return {"fact": fact, "sha256": fingerprint(cases), "total": total, "groups": groups,
            "diagnostics": diagnostics, "first": _timing(cold), "repeat": _timing(warm), "queries": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--facts", choices=("state", "contexts"), required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.facts), sort_keys=True, indent=2))
