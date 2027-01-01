"""Finite observations of selected integer arguments, over one local entry.

Reinterpret an existing component DAG. True/false order is known for a
sequence of ordered storage joins and conditional expressions, never guessed for an
unordered list of reaching definitions.
"""
import operator

from . import argument_dependency as components
from .argument_bounds import _DECIMAL, _MAX
from .argument_sources import _at
from .decision_errors import Exhausted, Unsupported
from .input_influence import _compare, _finish, _inputs, unknown
from .scalar import _JS
from .structure import enclosing, function_name

_BINARY = {"+": operator.add, "-": operator.sub, "*": operator.mul,
           "==": operator.eq, "===": operator.eq, "!=": operator.ne, "!==": operator.ne,
           ">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}


def _need(ok, msg="expected exact small integer components"):
    if not ok:
        raise Unsupported(msg)


def _arrival(ir, node):
    """The entire call must postdominate entry in an ordinary acyclic prefix."""
    _need(not ir.reasons, "incomplete argument observation graph")
    if len(ir.blocks) > 256:
        raise Exhausted("argument arrival limit exceeded")
    active, done = set(), set()

    def check(i):
        if i in done:
            return
        code = ir.code[i]
        if len(code) == 1 and code[0].action.kind == "expr" and code[0].action.value == node:
            done.add(i)
            return
        _need(i not in active and ir.succ[i] and ir.blocks[i]["kind"] in {"entry", "statement", "branch"}
              and all(ins.action.kind in {"test", "bind", "store"} for ins in code),
              "not all ordinary paths reach this argument observation")
        active.add(i)
        for child, kind in ir.succ[i]:
            _need(kind in ("next", "true", "false"), "unsupported argument arrival edge")
            check(child)
        active.remove(i)
        done.add(i)

    check(0)


def _ordered(row, parts, lang):
    """Choose one value per input row, following the last write first."""
    count = row["valueCount"]
    flags = row.get("writeOnTrue", [])
    _need(type(count) is int and 2 <= count <= 9 and len(parts) == 2 * count - 1
          and type(flags) is list and len(flags) == count - 2 and all(type(v) is bool for v in flags),
          "missing or inconsistent component write order")
    tests = parts[count:]
    if lang not in _JS and lang not in {"c", "cpp", "python"}:
        _need(all(type(v) is bool for column in tests for v in column))
    if not flags:
        return [a if t else b for a, b, t in zip(*parts, strict=True)]

    # The inherited choices form a contiguous range of value edges.
    # Each newer true write adds a left endpoint, a false write a right
    # endpoint. Repeated tests still read exactly the same input row.
    def choose(i):
        first, last = 0, count - 1
        for level, positive in enumerate(flags):
            if bool(tests[level][i]) == positive:
                return parts[first if positive else last][i]
            if positive:
                first += 1
            else:
                last -= 1
        return parts[first if tests[-1][i] else last][i]

    return [choose(i) for i in range(len(tests[-1]))]


def _columns(graph, contents, lang, budget):
    n = len(graph["parameters"])
    total = 1 << n
    work = total * len(graph["nodes"])
    limit = min(budget, 16384)
    if work > limit:
        raise Exhausted("argument input table limit exceeded")
    memo = {}

    def visit(i):
        nonlocal work
        if i in memo:
            return memo[i]
        row = graph["nodes"][i]
        kind = row["kind"]
        edges = row.get("edges", ())
        parts = [visit(e["to"]) for e in edges]
        op = row.get("operator")
        if kind == "parameter":
            values = [(k >> row["index"]) & 1 for k in range(total)]
        elif kind == "literal":
            site = row["site"]
            span = site["byteOffset"]
            raw = contents[site["file"]][span["start"]:span["end"]]
            _need(row["literalKind"] == "integer" and _DECIMAL.fullmatch(raw))
            values = [int(raw)] * total
        elif kind in ("field", "element", "guarded-values") and "valueCount" in row:
            if kind == "guarded-values":
                _need(row["valueCount"] == 2 and all("definition" not in e for e in edges),
                      "expected an ordered conditional expression")
            else:
                work += total * max(0, len(parts) // 2 - 1)
                if work > limit:
                    raise Exhausted("argument choice table limit exceeded")
            values = _ordered(row, parts, lang)
        elif kind in ("field", "element", "read", "group") and len(parts) == 1:
            values = parts[0]
        elif kind in ("predicate", "binary") and op in _BINARY and len(parts) == 2:
            _need(all(type(v) is int for p in parts for v in p))
            values = list(map(_BINARY[op], *parts))
        elif kind == "unary" and op in ("+", "-") and len(parts) == 1:
            _need(all(type(v) is int for v in parts[0]))
            values = list(map(operator.neg, parts[0])) if op == "-" else parts[0]
        else:
            raise Unsupported("unsupported scalar component in argument observation")
        _need(all(-_MAX <= x <= _MAX for x in values), "intermediate outside small integer bounds")
        memo[i] = values
        return values

    results = [visit(k) for k in graph["roots"]]
    _need(all(type(v) is int for column in results for v in column))
    return list(zip(*results, strict=True))


def describe(callers, file, node, lang, *, contract, _plans=None):
    try:
        return _observe(callers, file, node, lang, contract, _plans)
    except (Exhausted, RecursionError) as exc:
        return dict(unknown(str(exc) or "argument influence limit exceeded"), status="exhausted")
    except Unsupported as exc:
        return unknown(str(exc) or "unsupported argument influence")


def _observe(callers, file, node, lang, contract, _plans):
    owner = enclosing(node)
    _need(owner and not owner.has_error, "expected a regular procedure")
    if owner.descendant_count > 4096 or owner.end_byte - owner.start_byte > 262144:
        raise Exhausted("argument input owner limit exceeded")
    name = function_name(owner, lang)
    _need(name, "expected a named procedure")
    options = dict(entry=name, inputMask=contract["mask"], outputMask=contract["outputMask"],
                   conditions="definitions")
    if "storage" in contract:
        options["storage"] = contract["storage"]
    graph = components.describe(callers, file, node, lang, contract=options, _plans=_plans, _arrival=_arrival)
    if not graph["complete"]:
        return dict(unknown(graph["reasons"][0]), status=graph["status"])
    _need(graph["entry"] == _at(file, owner) and not graph["invocations"], "expected local arguments")
    values = _columns(graph, callers.ev._data, lang, callers.max_work)
    n = len(graph["parameters"])
    mask = contract["mask"]
    reached, change, _ = _compare(values, n, mask)
    selected = _inputs(n, mask)
    evidence = [dict(site, role="parameter", index=i) for i, site in enumerate(graph["parameters"])]
    outputs = components.indices(options["outputMask"], len(graph["arguments"]))
    evidence.extend(dict(graph["arguments"][i], role="observed argument", index=i) for i in outputs)
    evidence.extend(dict(r["site"], role=r["kind"]) for r in graph["nodes"] if r["kind"] != "parameter")
    base = dict(evidence=evidence, assumptions=[
        "each parameter is independently the integer zero or one, not a Boolean",
        "small mathematical integers, no implicit conversion, hidden effects or exceptional exits",
        "selected argument values on normal evaluation in this local procedure"])
    answer = _finish(contract, base, selected, "parameters", [2] * n, reached, change, None)
    answer.update(scope="call-arguments", point=graph["site"], outputMask=options["outputMask"],
                  argumentCount=len(graph["arguments"]), domain="binary-integers")
    if "storage" in options:
        answer.update(storage=options["storage"])
    return answer
