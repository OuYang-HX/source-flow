"""Explicit call edges for hand-built, source-only layout calculations."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from math import ceil
from statistics import median
from typing import NamedTuple

EXTENSIONS = ("java", "py", "js", "ts", "tsx", "ets", "go", "c", "cpp", "rs")
MODULES = {"js", "ts", "tsx", "ets"}
Span = tuple[int, int]


class Edge(NamedTuple):
    caller: str
    callee: str
    declaration: Span
    index: int
    argument: Span


@dataclass
class Labels:
    positive: tuple
    negative: tuple
    uncertain: tuple


@dataclass
class Case:
    scenario: str
    extension: str
    sources: dict[str, str]
    file: str
    seed: Span
    boundary: str
    sites: Labels
    positional: Labels
    upstream: Labels


def tag(label: str, text: str) -> str:
    return f"«{label}»{text}«/»"


def call(label: str, name: str, first: str, second: str) -> str:
    args = ", ".join(tag(label + str(i), arg) for i, arg in enumerate((first, second)))
    return tag(label, f"{name}({args})")


def _strip(sources):
    """Remove marks, recording nested expression and declaration byte ranges."""
    plain, locations = {}, {}
    for file, source in sources.items():
        stack, parts = [], []
        start = offset = 0
        for mark in re.finditer(r"«(\w+|/)»", source):
            part = source[start:mark.start()]
            parts.append(part)
            offset += len(part.encode())
            start = mark.end()
            if mark[1] == "/":
                label, left = stack.pop()
                if label in locations:
                    raise ValueError(label)
                locations[label] = (file, (left, offset))
            else:
                stack.append((mark[1], offset))
        if stack:
            raise ValueError(stack)
        plain[file] = "".join(parts) + source[start:]
    return plain, locations


def _case(scenario, ext, sources, routes, selected, boundary=""):
    """Routes and selected argument labels are handwritten, never inferred."""
    plain, loc = _strip(sources)
    file, seed = loc["seed"]
    sites, positional = [[], [], []], [[], [], []]
    candidates, uncertain = {}, []
    for site, route in routes.items():
        # A distinct same-name declaration is a known decoy. A callback that
        # might refer to the target is neither a positive nor a negative.
        bucket = {"target": 0, "other": 1, None: 2}.get(route)
        if bucket is not None:
            sites[bucket].append(loc[site])
        owner, declaration = loc["target" if bucket is not None else route]
        for i in range(2):
            key = site + str(i)
            caller, argument = loc[key]
            edge = Edge(caller, owner, declaration, i, argument)
            if bucket is not None:
                positional[bucket].append(edge)
            if route is None:
                uncertain.append(edge)
            else:
                candidates[key] = edge
    positives = tuple(candidates[key] for key in selected)
    negatives = tuple(v for k, v in candidates.items() if k not in selected)
    return Case(scenario, ext, plain, file, seed, boundary,
                Labels(*map(tuple, sites)), Labels(*map(tuple, positional)),
                Labels(positives, negatives, tuple(uncertain)))


def _file(ext, body, owner="Sheet", imports=""):
    prefix = ("#" if ext == "py" else "//") + " 布局\n"
    if ext == "java":
        body = f"class {owner} {{\n{body}}}\n"
    if ext == "go":
        prefix += "package " + ("spare" if owner == "Spare" else "ui") + "\n"
    return prefix + imports + body


def _function(ext, label, name, params, result, copies=(), *, guard=None, export=False, callback=False):
    param, head, declaration = {
        "java": ("int {}", "static int {}({})", "int "),
        "c": ("int {}", "int {}({})", "int "),
        "cpp": ("int {}", "int {}({})", "int "),
        "go": ("{} int", "func {}({}) int", ""),
        "rs": ("{}: i32", "fn {}({}) -> i32", "let "),
        "py": ("{}", "def {}({})", ""),
        "js": ("{}", "function {}({})", "let "),
    }.get(ext, ("{}: number", "function {}({}): number", "let "))
    args = ", ".join(param.format(p) for p in params)
    if ext == "c" and not params:
        args = "void"
    if callback:
        args = {"go": "measure func(int, int) int", "py": "measure", "js": "measure"}.get(
            ext, "measure: (a: number, b: number) => number")
    header = head.format(name, args)
    semi = "" if ext in ("go", "py") else ";"
    statements = []
    for key, expression in copies:
        op = " := " if ext == "go" else " = "
        statements.append(declaration + key + op + expression + semi)
    if guard:
        if ext == "py":
            statements.append("if gap > 0:\n        return " + guard)
        else:
            test = "gap > 0" if ext in ("go", "rs") else "(gap > 0)"
            statements.append(f"if {test} {{ return {guard}{semi} }}")
    statements.append("return " + result + semi)
    body = "\n    ".join(statements)
    text = header + (":\n    " + body if ext == "py" else " {\n    " + body + "\n}")
    prefix = "export " if export and ext in MODULES else ""
    return prefix + (tag(label, text) if label else text) + "\n"


def examples(ext: str):
    path = "Sheet." + ext
    pair = ("tile", "gap")

    def target(read="tile", copies=(), **kwargs):
        return _function(ext, "target", "measure", pair, tag("seed", read), copies, **kwargs)

    def entry(result, copies=()):
        return _function(ext, "", "preview", (), result, copies)

    def local(scenario, code, routes, selected, boundary=""):
        return _case(scenario, ext, {path: _file(ext, code)}, routes, selected, boundary)

    one = {"near": "target"}
    literal = entry(call("near", "measure", "12", "4"))
    yield local("second_parameter", target("gap") + literal, one, ["near1"])
    copied = target("width", (("unit", "tile"), ("width", "unit")))
    yield local("local_copies", copied + literal, one, ["near0"])
    combined = target("width", (("width", "tile + gap"),))
    twice = entry(call("near", "measure", "pad", "pad"), (("pad", "3"),))
    yield local("same_argument", combined + twice, one, ["near0", "near1"])
    calls = call("first", "measure", "2", "7") + " + " + call("second", "measure", "3", "9")
    yield local("two_sites", target() + entry(calls),
                {"first": "target", "second": "target"}, ["first0", "second0"])

    def wrapper(left, right, copies=()):
        return _function(ext, "wrapper", "layout", ("left", "right"),
                         call("near", "measure", left, right), copies)

    two = {"near": "target", "far": "wrapper"}
    outer = entry(call("far", "layout", "9", "6"))
    swap = wrapper("right", "left")
    yield local("swap", target("gap") + swap + outer, two, ["near1", "far0"])
    yield local("constant_stop", target("gap") + wrapper("left", "3") + outer, two, ["near1"])
    yield local("join_operands", target() + wrapper("left + right", "2") + outer,
                two, ["near0", "far0", "far1"])
    yield local("shared_upstream", combined + wrapper("right", "right") + outer,
                two, ["near0", "near1", "far1"])
    mid = wrapper("width", "left", (("unit", "right"), ("width", "unit")))
    top = _function(ext, "top", "panel", ("top", "side"), call("middle", "layout", "side", "top"))
    yield local("three_calls", target() + mid + top + entry(call("far", "panel", "10", "3")),
                {"near": "target", "middle": "wrapper", "far": "top"}, ["near0", "middle1", "far0"])

    yield local("no_caller", target(), {}, [], "missing-caller")
    yield local("open_chain", target() + swap, one, ["near0"], "missing-caller")
    recursive = target(guard=call("again", "measure", "tile", "gap - 1"))
    yield local("recursion", recursive + literal,
                {"near": "target", "again": "target"}, ["near0", "again0"], "cycle")
    if ext in {"py", "js", "ts", "tsx", "go"}:
        callback = _function(ext, "", "forward", (), call("maybe", "measure", "3", "1"), callback=True)
        yield local("dynamic_only", target() + callback, {"maybe": None}, [], "dynamic")
        yield local("dynamic_and_direct", target() + literal + callback,
                    {"near": "target", "maybe": None}, ["near0"], "dynamic")

    if ext not in MODULES | {"java", "py", "go"}:
        return
    for mode in ("cross_file", "same_name", "import_alias"):
        alias = mode == "import_alias"
        if alias and ext in ("java", "go"):
            continue
        name = "resize" if alias else "measure"
        imports = ""
        if ext == "java":
            name = "Sheet.measure"
        elif ext == "py":
            imports = "from Sheet import measure" + (" as resize" if alias else "") + "\n"
        elif ext in MODULES:
            imports = "import { measure" + (" as resize" if alias else "") + " } from './Sheet';\n"
        files = {path: _file(ext, target(export=True)),
                 "View." + ext: _file(ext, entry(call("near", name, "8", "2")), "View", imports)}
        routes = dict(one)
        if mode == "same_name":
            duplicate = _function(ext, "other", "measure", pair, "gap", export=True)
            wrong = _function(ext, "", "extra", (), call("wrong", "measure", "1", "5"))
            prefix = "spare/" if ext == "go" else ""
            files[prefix + "Spare." + ext] = _file(ext, duplicate + wrong, "Spare")
            routes["wrong"] = "other"
        yield _case(mode, ext, files, routes, ["near0"])


def corpus():
    return [case for ext in EXTENSIONS for case in examples(ext)]


def fingerprint(cases):
    data = json.dumps([asdict(c) for c in cases], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def _span(offset):
    start, end = offset["start"], offset["end"]
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise ValueError("invalid byteOffset")
    return start, end


def _completion(report):
    complete = report["complete"]
    if type(complete) is not bool or not isinstance(report["reasons"], list):
        raise ValueError("invalid completion status")
    if not complete and not report["reasons"]:
        raise ValueError("incomplete without a reason")
    return complete


def reported_edges(report):
    if report["scope"] != "snapshot-direct":
        raise ValueError("missing snapshot scope")
    result = set()
    for row in report["edges"]:
        index = row["parameterIndex"]
        if type(index) is not int or index < 0:
            raise ValueError("invalid parameter index")
        result.add(Edge(row["callerFile"], row["calleeFile"], _span(row["calleeByteOffset"]),
                        index, _span(row["argumentByteOffset"])))
    return result


@dataclass
class Observation:
    complete: bool
    reasons: list
    claims: dict[str, set]
    unresolved: int = 0
    rejected: int = 0


def _query(fact, inspector, resolver, evaluator, file, seed):
    if fact == "callers":
        report = inspector.at(file, *seed, facts="callers")["facts"]["callers"]
        return Observation(_completion(report), report["reasons"], {"upstream": reported_edges(report)})
    names = "calls" if fact == "calls" else "calls,reaching"
    facts = inspector.at(file, *seed, facts=names)["facts"]
    calls = facts["calls"]
    sites = {(r["file"], _span(r["byteOffset"])) for r in calls["references"]}
    if fact == "calls":
        return Observation(_completion(calls), calls["reasons"], {"sites": sites})

    # Legacy projection. Verify only old name candidates, then select only
    # parameters that directly reach the seed. No fixture label enters here.
    from jstring.direct_calls import Unresolved

    reaching = facts["reaching"]
    direct = {_span(reaching["definitions"][i]["byteOffset"])
              for i in reaching.get("reachingDefinitions", [])
              if reaching["definitions"][i]["kind"] == "parameter"}
    result = Observation(_completion(calls) and _completion(reaching),
                         calls["reasons"] + reaching["reasons"],
                         {"sites": set(), "positional": set(), "upstream": set()})
    for caller, span in sites:
        node = evaluator.exact_node(caller, *span)
        if node is None:
            result.unresolved += 1
            continue
        try:
            target = resolver.resolve(caller, node)
        except Unresolved:
            result.unresolved += 1
            continue
        start, end = target.unit.byte_range
        if target.file != file or not start <= seed[0] < seed[1] <= end:
            result.rejected += 1
            continue
        result.claims["sites"].add((caller, span))
        for index, (param, arg) in enumerate(zip(target.params, target.arguments, strict=True)):
            edge = Edge(caller, target.file, (start, end), index, arg.byte_range)
            result.claims["positional"].add(edge)
            if param.byte_range in direct:
                result.claims["upstream"].add(edge)
    return result


def score(labels: Labels, observed: set | None) -> Counter:
    known, negative, pending = map(set, (labels.positive, labels.negative, labels.uncertain))
    result = Counter(positive=len(known), negative=len(negative), uncertain=len(pending),
                     withPositive=int(bool(known)))
    if observed is None:
        result.update(errorPositive=len(known), errorNegative=len(negative), errorUncertain=len(pending))
    else:
        result.update(tp=len(observed & known), missingKnown=len(known - observed),
                      fp=len(observed & negative), uncertainClaims=len(observed & pending),
                      outside=len(observed - known - negative - pending),
                      exactWithPositive=int(bool(known) and observed == known))
    return result


def _timing(ns):
    if not ns:
        return {"queries": 0}
    return {"queries": len(ns), "medianUs": round(median(ns) / 1000, 2),
            "p95Us": round(sorted(ns)[ceil(len(ns) * 0.95) - 1] / 1000, 2)}


def evaluate(fact, *, details=False, cases=None):
    from jstring import Evaluator, Inspector
    from jstring.direct_calls import DirectCalls

    tasks = {"calls": ("sites",), "direct": ("sites", "positional", "upstream"),
             "callers": ("upstream",)}[fact]
    if cases is None:
        cases = corpus()
    overall = defaultdict(Counter)
    groups = {key: defaultdict(lambda: defaultdict(Counter))
              for key in ("extension", "scenario", "boundary")}
    diagnostics = Counter()
    first, repeat, rows = [], [], []
    for c in cases:
        closed = not c.boundary
        roots = Counter(total=1, closed=int(closed), open=int(not closed))
        diagnostic = None
        try:
            start = time.perf_counter_ns()
            evaluator = Evaluator(c.sources)
            inspector = Inspector(evaluator)
            resolver = DirectCalls(evaluator) if fact == "direct" else None
            result = _query(fact, inspector, resolver, evaluator, c.file, c.seed)
            middle = time.perf_counter_ns()
            replay = _query(fact, inspector, resolver, evaluator, c.file, c.seed)
            end = time.perf_counter_ns()
            first.append(middle - start)
            repeat.append(end - middle)
            if result != replay:
                raise ValueError("changed on repeat")
            if not result.complete:
                roots["incomplete"] += 1
                diagnostic = str(result.reasons)
            if fact == "direct":
                roots.update(unresolvedSites=result.unresolved, otherTargets=result.rejected)
            if fact == "callers":
                roots.update(openClaimedComplete=int(not closed and result.complete),
                             closedReportedUnknown=int(closed and not result.complete))
        except Exception as exc:
            result = None
            roots["errors"] += 1
            diagnostic = f"{type(exc).__name__}: {exc}"
        if diagnostic:
            diagnostics[diagnostic] += 1
        scores = {"roots": roots}
        for task in tasks:
            observed = None if result is None else result.claims[task]
            scores[task] = score(getattr(c, task), observed)
        for group in (overall, *(by[getattr(c, key) or "closed"] for key, by in groups.items())):
            for name, counts in scores.items():
                group[name].update(counts)
        if details:
            rows.append({"scenario": c.scenario, "extension": c.extension, "boundary": c.boundary,
                         "file": c.file, "seed": c.seed, "diagnostic": diagnostic,
                         "expected": {k: asdict(getattr(c, k)) for k in tasks},
                         "observed": None if result is None else
                         {k: sorted(result.claims[k]) for k in tasks},
                         "complete": None if result is None else result.complete})
    report = {"fact": fact, "sha256": fingerprint(cases), "overall": overall, "groups": groups,
              "diagnostics": diagnostics, "first": _timing(first), "repeat": _timing(repeat)}
    if details:
        report["queries"] = rows
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--facts", required=True, choices=("calls", "direct", "callers"))
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.facts, details=args.details), indent=2, sort_keys=True))
