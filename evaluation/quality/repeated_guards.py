"""Finite Boolean first-event oracle. No parsing or execution is used to label cases."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
import operator
from pathlib import Path
from time import perf_counter_ns
from typing import NamedTuple


_FILE = "Layout.java"
_TARGET = "x"
_BINARY = {"&": operator.and_, "|": operator.or_, "^": operator.xor, "==": operator.eq, "!=": operator.ne}


class _Ref(NamedTuple):
    slot: str
    start: int
    end: int


class _Source:
    """Print a neutral plan while recording token coordinates in that same plan."""

    def __init__(self):
        self.pieces = []
        self.offset = 0
        self.selected = None
        self.declaration = None

    def put(self, text):
        self.pieces.append(text)
        self.offset += len(text.encode("utf-8"))

    def ref(self, slot):
        start = self.offset
        # Equal spellings in disjoint blocks have distinct lexical identities.
        self.put("x" if slot == "sibling" else slot)
        return _Ref(slot, start, self.offset)

    def expr(self, term):
        if type(term) is bool:
            self.put("true" if term else "false")
            return term
        if isinstance(term, str):
            return self.ref(term)
        op, *args = term
        self.put("(")
        if op == "!":
            self.put("!")
            result = (op, self.expr(args[0]))
        else:
            left = self.expr(args[0])
            self.put(" ? " if op == "?:" else f" {op} ")
            right = self.expr(args[1])
            result = (op, left, right)
            if op == "?:":
                self.put(" : ")
                result += (self.expr(args[2]),)
        self.put(")")
        return result

    def block(self, plan, indent="    "):
        annotated = []
        for op, *args in plan:
            self.put(indent)
            if op in {"let", "set", "select", "assign-selected"}:
                if op in {"let", "select"}:
                    self.put("boolean ")
                dest = self.ref(args[0])
                if op in {"select", "assign-selected"}:
                    if self.selected is not None or dest.slot != _TARGET:
                        raise ValueError("expected one target")
                    self.selected = dest
                if op in {"select", "let"} and dest.slot == _TARGET:
                    self.declaration = dest
                self.put(" = ")
                annotated.append((op, dest, self.expr(args[1])))
                self.put(";\n")
            elif op == "return":
                start = self.offset
                self.put("return ")
                annotated.append((op, start, self.expr(args[0])))
                self.put(";\n")
            elif op in {"break", "continue"}:
                annotated.append((op,))
                self.put(op + ";\n")
            elif op in {"if", "while", "scope"}:
                if op == "scope":
                    test = span = None
                else:
                    self.put(op + " ")
                    start = self.offset
                    self.put("(")
                    test = self.expr(args[0])
                    self.put(")")
                    span = start, self.offset
                    self.put(" ")
                self.put("{\n")
                yes = self.block(args[1], indent + "  ")
                self.put(indent + "}")
                no = ()
                if len(args) > 2 and args[2]:
                    self.put(" else {\n")
                    no = self.block(args[2], indent + "  ")
                    self.put(indent + "}")
                self.put("\n")
                annotated.append((op, span, test, yes, no))
            else:
                raise ValueError("unrecognized statement")
        return tuple(annotated)


class _Hit(Exception):
    """The first event ends the selected value's lifetime for this valuation."""


class _Path:
    def __init__(self, values):
        self.values = values
        self.active = False

    def value(self, expr):
        if type(expr) is bool:
            return expr
        if isinstance(expr, _Ref):
            if self.active and expr.slot == _TARGET:
                raise _Hit("read", expr.start, expr.end)
            return self.values[expr.slot]
        op, *args = expr
        a = self.value(args[0])
        if op == "!":
            return not a
        if op == "&&":
            return a and self.value(args[1])
        if op == "||":
            return a or self.value(args[1])
        if op == "?:":
            return self.value(args[1] if a else args[2])
        return _BINARY[op](a, self.value(args[1]))

    def traverse(self, block):
        for op, *args in block:
            if op in {"let", "set", "select", "assign-selected"}:
                dest, expr = args
                value = self.value(expr)
                if self.active and dest.slot == _TARGET:
                    raise _Hit("overwrite", dest.start, dest.end)
                self.values[dest.slot] = value
                if op in {"select", "assign-selected"}:
                    self.active = True
            elif op == "return":
                self.value(args[1])
                raise _Hit("exit" if self.active else "bypass", args[0], args[0] + 6)
            elif op in {"break", "continue"}:
                return op
            elif op == "while":
                span, test, body, _ = args
                seen = set()
                while True:
                    # At this same header, equal finite state implies equal
                    # future. No loop in the plans contains the selected write.
                    state = self.active, tuple(sorted(self.values.items()))
                    if state in seen:
                        if not self.active:
                            raise ValueError("unexpected unselected cycle")
                        raise _Hit("cycle", *span)
                    seen.add(state)
                    if not self.value(test) or self.traverse(body) == "break":
                        break
            elif op in {"scope", "if"}:
                _, test, yes, no = args
                edge = self.traverse(yes if op == "scope" or self.value(test) else no)
                if edge:
                    return edge
            else:
                raise ValueError("unrecognized transfer")
        return None


def _case(group, plan, params=("a", "b", "c")):
    source = _Source()
    signature = ", ".join("boolean " + p for p in params)
    source.put("class Layout {\n  static boolean row(" + signature + ") {\n")
    annotated = source.block(plan)
    source.put("  }\n}\n")
    if source.selected is None or source.declaration is None or len(params) > 7:
        raise ValueError("invalid fixture")
    outcomes = []
    for bits in product((False, True), repeat=len(params)):
        try:
            _Path(dict(zip(params, bits, strict=True))).traverse(annotated)
        except _Hit as hit:
            outcomes.append(hit.args)
        else:
            raise ValueError("path has no outcome")
    events = sorted({event for event in outcomes if event[0] != "bypass"})
    if not events:
        raise ValueError("selected write never occurs")
    kinds = {event[0] for event in events}
    label = "must" if kinds == {"read"} else "never" if "read" not in kinds else "mixed"
    return dict(group=group, file=_FILE, source="".join(source.pieces), parameters=params,
                selected=source.selected[1:], declaration=source.declaration[1:],
                paths=outcomes, events=events, label=label)


_MARK = ("select", "x", True)
_READ = ("return", "x")
_END = ("return", False)
_KILL = ("set", "x", False)


def _if(test, *arm):
    return "if", test, arm


def _pairs(group, pairs):
    for first, second in pairs:
        for branch, end in ((_READ, _END), (_KILL, _END), (_END, _READ)):
            yield _case(group, (_MARK, _if(first, branch), _if(second, _READ), end))


def _decision(leaves, leaf, repeated=False, level=0):
    if leaves == 1:
        return leaf
    left = leaves // 2
    return ("if", "p0" if repeated else f"p{level}",
            (_decision(left, leaf, repeated, level + 1),),
            (_decision(leaves - left, leaf, repeated, level + 1),))


def _wide(n):
    if n == 1:
        return "a"
    return "||", _wide(n // 2), _wide(n - n // 2)


def fixtures():
    a, b, c, x = "a", "b", "c", "x"
    na, nb = ("!", a), ("!", b)
    both, either = ("&&", a, b), ("||", a, b)
    guards = (a, na, both, either, ("==", a, b), ("!=", a, b))
    yield from _pairs("repeat", ((g, h) for g in guards for h in (g, ("!", g))))
    relations = (
        (both, ("&&", b, a)), (both, ("||", na, nb)), (either, ("&&", na, nb)),
        (both, a), (a, both), (both, ("&&", b, c)), (either, ("&&", c, na)),
        (("==", a, b), ("^", a, b)), (("!=", a, b), ("||", ("&&", a, nb), ("&&", na, b))),
        (("&&", either, na), ("&&", na, b)),
        (("?:", a, b, c), ("||", both, ("&&", na, c))),
        (("&&", a, ("||", b, c)), ("||", both, ("&&", a, c))),
    )
    yield from _pairs("relations", relations)

    for var in (a, "gate"):
        prefix = (_MARK,) if var == a else (("let", var, a), _MARK)
        for value in (("!", var), b, ("^", var, b), ("==", var, b), True, False):
            change = "set", var, value
            yield _case("rewrite", (*prefix, _if(var, _READ), change, _if(var, _READ), _END))
            yield _case("rewrite", (*prefix, _if(var, change), _if(var, _KILL), _READ))

    for g, h in ((a, a), (a, na), (both, both), (either, a), (a, both),
                 (either, nb), (("==", a, b), ("^", a, b)), (both, c)):
        for hit, miss in ((_READ, _END), (_END, _READ)):
            yield _case("entry", (_if(g, ("return", True)), _MARK, _if(h, hit), miss))

    sibling = ("scope", None, (("let", "sibling", b), ("return", "sibling")))
    for body in ((), (_if(a, _READ),), (_if(a, _KILL),), (_if(a, _END), _if(na, _READ)),
                 (_if(a, _KILL), _if(a, _READ)), (_if(a, _KILL), _if(na, _READ)),
                 (_if(a, _END),), (_if(a, _END), _if(b, _READ))):
        yield _case("scope", (("scope", None, (_MARK, *body)), sibling))

    expressions = (
        ("||", ("&&", a, x), ("&&", na, x)), ("||", ("&&", a, x), ("&&", a, x)),
        ("&&", a, ("||", a, x)), ("||", a, ("&&", na, x)), ("&&", a, ("&&", na, x)),
        ("&&", ("?:", a, a, b), x), ("?:", a, x, ("&&", na, x)), ("|", ("&&", x, x), x),
        ("==", ("&&", a, x), ("&&", na, x)), ("?:", ("||", a, na), x, x),
        ("?:", both, ("||", b, x), ("&&", a, x)), ("&", ("||", a, x), ("||", na, x)),
    )
    for expr in expressions:
        yield _case("expressions", (_MARK, ("return", expr)))
        yield _case("expressions", (_MARK, ("set", x, expr), _READ))
    for tail in ((_END,), (_READ,), (_KILL, _READ), (_if(b, _READ), _END)):
        yield _case("expressions", (("let", x, a), ("assign-selected", x, ("&&", x, b)), *tail))

    stop, back = ("break",), ("continue",)
    off = "set", a, False
    loops = (
        (a, ()), (a, (off,)), (a, (_if(a, stop),)), (a, (_if(b, stop), back)),
        (a, (_if(na, _READ), off)), (a, (_if(b, _READ), ("set", a, nb))),
        (both, (off, back)), (either, (("set", a, b), ("set", b, False))),
        (("&&", a, x), (off,)), (("&&", a, nb), (_if(b, _READ), _KILL, stop)),
        (a, (("set", b, nb), _if(b, stop))), (a, (("set", a, b), ("set", b, na))),
    )
    for (test, body), end in product(loops, (_END, _READ)):
        yield _case("loops", (_MARK, ("while", test, body), end))

    for leaf, tail in ((_READ, ()), (_KILL, (_END,))):
        for count in (32, 64, 65, 128):
            params = tuple(f"p{i}" for i in range((count - 1).bit_length()))
            yield _case("budget", (_MARK, _decision(count, leaf), *tail), params)
        yield _case("budget", (_MARK, _decision(65, leaf, repeated=True), *tail), ("p0",))
    for width in (32, 64):
        yield _case("budget", (_MARK, ("return", ("||", _wide(width), x))), (a,))


_GROUPS = {"repeat": 36, "relations": 36, "rewrite": 24, "entry": 16,
           "scope": 8, "expressions": 28, "loops": 24, "budget": 12}


def freeze():
    groups, labels, seen, digest = Counter(), Counter(), set(), sha256()
    paths = bypass = 0
    for case in fixtures():
        if case["source"] in seen:
            raise ValueError("duplicate source")
        seen.add(case["source"])
        groups[case["group"]] += 1
        labels[case["label"]] += 1
        paths += len(case["paths"])
        bypass += sum(kind == "bypass" for kind, *_ in case["paths"])
        digest.update((json.dumps(case, sort_keys=True) + "\n").encode())
    if groups != _GROUPS:
        raise ValueError("changed denominators")
    return dict(schema=1, cases=len(seen), groups=groups, labels=labels, paths=paths, bypass=bypass,
                inputsSha256=digest.hexdigest(), scorerSha256=sha256(Path(__file__).read_bytes()).hexdigest())


def _expected(case):
    # The public contract exposes one synthetic exit for all normal returns.
    return {(k, None, None) if k == "exit" else (k, lo, hi) for k, lo, hi in case["events"]}


class _Invalid(ValueError):
    """A stable evidence validation error without any source text."""


def _check(valid, reason):
    if not valid:
        raise _Invalid(reason)


def _index(items, index):
    _check(type(index) is int and 0 <= index < len(items), "invalid evidence index")
    return items[index]


def _project(case, unit, selected, result):
    """Translate engine references into coordinates. No labels are read here."""
    status = result["status"]
    _check(result["kind"] == "local-write-uses" and status in {"must", "never", "unknown"}, "status")
    _check(result["complete"] is (status != "unknown") and isinstance(result["reasons"], list)
           and bool(result["reasons"]) == (status == "unknown")
           and all(isinstance(r, str) and r for r in result["reasons"]), "certainty")
    origin, reads, stops = result["definition"], result["firstUses"], result["stops"]
    _check(isinstance(reads, list) and isinstance(stops, list), "event lists")
    if origin is None:
        _check(not reads and not stops and status == "unknown", "unsupported partial result")
        return None
    _check(reads or stops, "empty evidence")
    implied = "never" if not reads else "must" if not stops else "unknown"
    _check(status == implied, "inconsistent status")
    reaching, ir = unit.reaching, unit.ir
    declaration = ir.bindings.declaration(selected)
    _check(declaration and declaration.byte_range == case["declaration"], "incorrect declaration")
    slot = ir.slots[declaration]
    raw = case["source"].encode()

    def coordinates(index, read=False, row=None):
        table = reaching.uses if read else reaching.defs
        nodes = reaching.use_nodes if read else reaching.def_nodes
        ref, token = _index(table, index), _index(nodes, index)
        lo, hi = token.byte_range
        line = raw.count(b"\n", 0, lo) + 1
        _check(raw[lo:hi] == b"x" and ir.bindings.declaration(token) == declaration, "wrong lexical binding")
        _check(ref["id"] == index and ref["slot"] == slot and ref["line"] == line
               and ref["byteOffset"] == {"start": lo, "end": hi}, "incorrect internal reference")
        _index(ir.blocks, ref["block"])
        if row is not None:
            _check(row["file"] == case["file"] and all(row[k] == ref[k] for k in (
                "id", "slot", "block", "byteOffset", "line")), "incorrect public reference")
        if read:
            _check(origin["id"] in ref["definitions"], "read unrelated to selected write")
        else:
            _check(ref["kind"] == "assignment", "unexpected write kind")
        return lo, hi

    _check(origin["kind"] == "assignment" and coordinates(origin["id"], row=origin) == case["selected"],
           "incorrect selected write")
    events = [("read", *coordinates(row["id"], True, row)) for row in reads]
    for stop in stops:
        kind, block, definition = stop["kind"], stop["block"], stop["definition"]
        item = _index(ir.blocks, block)
        if kind == "overwrite":
            _check(_index(reaching.defs, definition)["block"] == block, "wrong overwrite block")
            events.append((kind, *coordinates(definition)))
        elif kind == "exit":
            _check(item["kind"] == "exit" and definition is None, "incorrect shared exit")
            events.append((kind, None, None))
        elif kind == "cycle":
            _check(item["kind"] == "loop" and definition is None, "expected a loop header")
            events.append((kind, *_index(ir.nodes, block).byte_range))
        else:
            raise ValueError("unsupported stop evidence")
    _check(len(events) == len(set(events)), "duplicate evidence")
    return set(events)


def _score(case, status, observed):
    label = case["label"]
    if status == "unknown":
        if label == "mixed":
            decision = "mixedOpen" if observed is not None else "mixedOpaque"
        else:
            decision = "unresolved" + label.title()
    elif status == label:
        decision = "proved" + label.title()
    else:
        decision = "contradiction"
    required = _expected(case)
    if observed is None:
        return decision, "opaque", {"deferred": required}
    missing, extra = required - observed, observed - required
    evidence = "missing" if missing else "superset" if extra else "exact"
    return decision, evidence, {"covered": required & observed, "missing": missing, "extra": extra}


def run(*, details=False):
    from jstring import Inspector, uses
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    report = freeze()
    report["engineSha256"] = sha256(Path(uses.__file__).read_bytes()).hexdigest()
    decisions, evidence, failures, review = Counter(), Counter(), [], []
    by_group, sites = defaultdict(Counter), defaultdict(Counter)
    cold = warm = size = 0
    for i, case in enumerate(fixtures()):
        group = case["group"]
        for kind, _, _ in _expected(case):
            sites[kind]["required"] += 1
        try:
            file = case["file"]
            view = Inspector({file: case["source"]})
            ev = view.evaluator
            node = ev.exact_node(file, *case["selected"])
            _check(node and node.type == "identifier" and not ev.root_of(file).has_error, "source anchor")
            unit = view._unit(enclosing(node), ev.language_of(file))
            flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
            start = perf_counter_ns()
            first = uses.describe(flow, file, node, unit)
            middle = perf_counter_ns()
            repeat = uses.describe(flow, file, node, unit)
            end = perf_counter_ns()
            cold += middle - start
            warm += end - middle
            size += len(json.dumps(first, separators=(",", ":"), sort_keys=True).encode())
            _check(first == repeat, "unstable result")
            observed = _project(case, unit, node, first)
            decision, match, parts = _score(case, first["status"], observed)
            for category, events in parts.items():
                for kind, _, _ in events:
                    sites[kind][category] += 1
            if decision == "contradiction" or match == "missing":
                failures.append(dict(index=i, group=group, decision=decision, evidence=match))
            if details:
                review.append(dict(index=i, group=group, expected=case["label"], status=first["status"],
                                   decision=decision, evidence=match, reasons=first["reasons"],
                                   sites={key: sorted(items) for key, items in parts.items()}))
        except Exception as exc:
            decision, match = "error", "invalid"
            failures.append(dict(index=i, group=group, error=str(exc) if isinstance(exc, _Invalid)
                                 else type(exc).__name__))
        decisions[decision] += 1
        evidence[match] += 1
        by_group[group].update((decision, match))
    report.update(decisions=decisions, evidence=evidence, byGroup=dict(by_group), sites=dict(sites),
                  failures=failures, coldMs=cold/1e6, warmMs=warm/1e6, factBytes=size)
    if details:
        report["review"] = review
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--freeze", action="store_true")
    options.add_argument("--details", action="store_true")
    args = parser.parse_args()
    result = freeze() if args.freeze else run(details=args.details)
    print(json.dumps(result, indent=2, sort_keys=True))
    if result.get("failures"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
