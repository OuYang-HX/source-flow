"""Finite zero partitions for explicit identity effects, through a selected top-level observation."""
from __future__ import annotations

from copy import copy

from .direct_calls import parameters
from .guarded_events import _check
from .handle_guards import split
from .handle_protocol import _Analysis, _bounded
from .structure import position

ASSUMPTION = ("numeric formals stay fixed, only zero vs nonzero matters, "
              "all such combinations included in declaration order, last varies fastest")
_MAX_FORMALS = 4
_MAX_TESTS = 16
_MAX_EVENTS = 768
_MAX_SITES = 1536


class _Path(_Analysis):
    """Copies share the summaries, completed event prefix and global work limit."""

    def charge(self, n=1):
        self.budget[0] -= n
        _bounded(self.budget[0] >= 0, "conditional handle work limit exceeded")

    def fork(self):
        other = copy(self)
        for name in ("env", "slots", "fixed", "states", "events", "observed", "tests"):
            setattr(other, name, getattr(self, name).copy())
        if self.costs is not None:
            # Handle numbers are local to a trace. Two arms can both acquire
            # index k with different costs after the same incoming prefix.
            other.costs = self.costs.copy()
        return other


def _partition(rows, size, index, equal):
    bit = 1 << (size - index - 1)
    yes, no = [], []
    for row in rows:
        (yes if (not row & bit) == equal else no).append(row)
    return yes, no


def _walk(paths, stmts, params, depth, *, exits=None):
    """Split only the rows that actually reach this test. No cross products at joins."""
    _bounded(depth <= 8, "handle branch nesting limit exceeded")
    lang = paths[0].lang
    for ordinal, stmt in enumerate(stmts, 1):
        if exits is not None:
            if not paths:
                break
            from .handle_exits import bare_return
            if bare_return(stmt,lang):
                exits.extend((path,stmt) for path in paths)
                return []
        if not depth:
            # Only a top-level last statement can be an exit checkpoint.
            for path in paths:
                path.cursor = ordinal
        test = split(stmt, lang, params)
        if test is None:
            for path in paths:
                path.advance(stmt, arm=bool(depth))
            continue
        index, equal, yes, no = test
        new = []
        for path in paths:
            path.charge(1 + len(path.inputs))
            _bounded(len(path.tests) < _MAX_TESTS, "handle test limit exceeded")
            left, right = _partition(path.inputs, len(params), index, equal)
            # Clone before either arm can mutate the shared prefix.
            other = path.fork() if left and right else path
            for child, rows, taken, body in ((path, left, True, yes), (other, right, False, no)):
                if rows:
                    child.inputs = rows
                    child.tests.append(dict(site=position(stmt), parameter=index, equal=equal, taken=taken))
                    new.extend(_walk([child], body, params, depth+1, exits=exits))
        paths = new
    return paths


def solve(callers, file, lang, owner, node, options, *, plans=None):
    initial = _Path(callers, file, lang, owner, options, plans=plans)
    formals = parameters(owner, lang)
    _bounded(len(formals) <= _MAX_FORMALS, "conditional handle parameter limit exceeded")
    params = tuple(p.text for p in formals)
    size = 1 << len(params)
    initial.inputs = list(range(size))
    initial.tests = []
    initial.budget = [8192]
    prefix = []
    for stmt in initial.rows:
        prefix.append(stmt)
        if stmt.start_byte <= node.start_byte and node.end_byte <= stmt.end_byte:
            _check(split(stmt, lang, params) is None, "expected a top-level observation after all branches")
            break
    else:
        _check(False, "unknown observation range")
    traces = _walk([initial], prefix, params, 0)
    _bounded(sum(len(t.events) for t in traces) <= _MAX_EVENTS and sum(t.sites for t in traces) <= _MAX_SITES,
             "conditional handle witness limit exceeded")
    results, disallowed = [], []
    for path in sorted(traces, key=lambda t: t.inputs[0]):
        _check(node in path.observed and path.observed[node][2] == len(path.events),
               "expected a direct observation on every path")
        answer = path.answer(node, options)
        if answer["comparison"] == "present":
            disallowed.extend(path.inputs)
        results.append(dict(answer, model=options["model"], rows=path.inputs, tests=path.tests))
    return dict(status="solved", comparison="present" if disallowed else "absent", complete=True,
                parameters=[position(p) for p in formals], inputs=size, paths=results,
                disallowed=sorted(disallowed))


def brief(fact):
    """Select one reproducible representative, keeping the complete row mask."""
    from .handle_protocol import brief as compact
    row = fact["disallowed"][0] if fact["disallowed"] else 0
    part = next(p for p in fact["paths"] if row in p["rows"])
    return dict(compact(part), branches=fact["branches"], inputs=fact["inputs"],
                paths=len(fact["paths"]), disallowed=fact["disallowed"], witnessRow=row,
                conditions=[dict(line=t["site"]["line"], parameter=t["parameter"], taken=t["taken"])
                            for t in part["tests"]])


def verify(f, side, path, check_one):
    """Require an exhaustive partition, a consistent branch tree and replayable local evidence."""
    from .handle_disposition import MODELS
    from .review_observations import _point
    from .review_queue import _clear

    bad = "unverified", None
    params, traces = f.get("parameters"), f.get("paths")
    n = f.get("inputs")
    model = f.get("model")
    if (f.get("branches") != "zero-tests" or model not in MODELS
            or type(f.get("assumptions")) is not list or ASSUMPTION not in f["assumptions"]
            or not _point(side, path) or f.get("events") != [] or f.get("handles") != []
            or type(params) is not list or len(params) > _MAX_FORMALS
            or type(n) is not int or n != 1 << len(params) or f.get("disallowed") != []
            or type(traces) is not list or not 1 <= len(traces) <= n):
        return bad
    start = side["byteOffset"]["start"]
    end = 0
    for parameter in params:
        if not _point(parameter, path) or not end <= parameter["byteOffset"]["start"] < start:
            return bad
        end = parameter["byteOffset"]["end"]
    if end > start:
        return bad
    found, forks = set(), {}
    signature = None
    events = sites = 0
    for part in traces:
        if (not _clear(part) or part.get("complete") is not True or part.get("status") != "solved"
                or part.get("comparison") != "absent" or part.get("model") != model
                or part.get("amountsHidden") is not f.get("amountsHidden")
                or part.get("check") != f.get("check")
                or "paths" in part or "branches" in part
                or type(part.get("tests")) is not list or len(part["tests"]) > _MAX_TESTS):
            return bad
        allowed = list(range(n))
        prev, decisions = end-1, ()
        for test in part["tests"]:
            if (not _clear(test) or type(test.get("parameter")) is not int
                    or not 0 <= test["parameter"] < len(params)
                    or type(test.get("equal")) is not bool or type(test.get("taken")) is not bool
                    or not _point(test.get("site"), path)):
                return bad
            span = test["site"]["byteOffset"]
            if not prev < span["start"] < span["end"] <= start:
                return bad
            prev = span["start"]
            guard = (span["start"], span["end"], test["parameter"], test["equal"])
            if forks.setdefault(decisions, guard) != guard:
                return bad
            taken = test["taken"]
            decisions += (taken,)
            allowed = _partition(allowed, len(params), test["parameter"], test["equal"])[0 if taken else 1]
        rows = part.get("rows")
        if (forks.setdefault(decisions, None) is not None or not allowed or type(rows) is not list
                or len(rows) != len(allowed) or not all(type(r) is int for r in rows)
                or rows != allowed or not found.isdisjoint(rows)):
            return bad
        found.update(rows)
        reason, mode = check_one(part, side, path)
        if reason is not None or signature is not None and mode != signature:
            return bad
        signature = mode
        events += len(part["events"])
        sites += sum(len(e["sites"]) for e in part["events"])
    if len(found) != n or events > _MAX_EVENTS or sites > _MAX_SITES:
        return bad
    return None, ("zero-tests", len(params), signature)
