"""Closed-form body-entry counts, conditional on reaching the selected loop."""
from __future__ import annotations

from tree_sitter import Node

from . import loops
from .ir import contains
from .model import children
from .predicates import parts
from .structure import enclosing, position


def _require(condition, reason="unsupported iteration proof"):
    if not condition:
        raise loops._Unknown(reason)


def _count(start, op, limit, step):
    """Given termination and a constant translation, locate the first false test."""
    test = loops._COMPARE[op]
    if not test(start, limit):
        return 0
    _require(step != 0)
    distance, stride = abs(start - limit), abs(step)
    if op == "==":
        count = 1
    elif op == "!=":
        count = distance // stride
    elif op in {"<=", ">="}:
        count = distance // stride + 1
    else:
        count = (distance - 1) // stride + 1
    # In particular, a != test has to land exactly on its boundary.
    _require(count > 0 and test(start + (count - 1) * step, limit)
             and not test(start + count * step, limit), "inconsistent iteration endpoints")
    return count


def _bounded(flow, unit, report):
    if report["proof"] == "false-guard":
        return 0
    # loops.describe has already proved unique reaching definitions, the
    # straight-line cycle and, for Java, absence of wrap even on the last step.
    ir = unit.ir
    _, op, limit = loops._guard(flow, ir, report["header"])
    blocks = {site["role"]: site["block"] for site in report["evidence"]}
    seed = ir.code[blocks["initialization"]][0]
    _require(seed.action.value and "update" in blocks, "missing counter evidence")
    start = loops._integer(flow, ir.lang, seed.action.value)
    step = loops._translation(flow, ir, blocks["update"], seed.slot)
    return _count(start, op, limit, step)


def _integer(node):
    sign = 1
    if node.type == "unary_operator":
        pair = parts(node)
        _require(len(pair) == 2 and pair[0].type in {"+", "-"}, "unsupported range sign")
        sign = -1 if pair[0].type == "-" else 1
        node = pair[1]
    _require(node.type == "integer" and node.end_byte - node.start_byte <= 76
             and node.text.isdigit() and (node.text == b"0" or not node.text.startswith(b"0")),
             "expected a bounded decimal range constant")
    return sign * int(node.text)


def _name(node):
    _require(node and node.type == "identifier" and node.end_byte - node.start_byte <= 128
             and node.text.isascii() and node.text not in {b"range", b"__builtins__", b"__debug__"},
             "ambiguous range or local binding")
    return node.text


def _assignment(stmt, kind):
    _require(stmt.type == "expression_statement" and len(items := children(stmt)) == 1
             and items[0].type == kind and len(terms := parts(items[0])) == 3,
             "expected a simple integer accumulator")
    return terms


def _range_body(ir, loop, statements, target, parameters):
    """Allow pass, or a fresh integer total updated only by the iteration variable."""
    body = children(loop.child_by_field_name("body"))
    _require(len(body) == 1, "expected one range body statement")
    if body[0].type == "pass_statement":
        _require(statements == [loop], "expected an isolated range loop")
        return
    _require(len(statements) in {2, 3} and statements[1] == loop, "expected an initialized range sum")
    total, assignment, seed = _assignment(statements[0], "assignment")
    _require(assignment.type == "=" and _name(total) not in parameters | {_name(target)})
    _integer(seed)
    left, op, right = _assignment(body[0], "augmented_assignment")
    _require(op.type in {"+=", "-="} and _name(left) == total.text and _name(right) == target.text
             and ir.bindings.declaration(left) == total and ir.bindings.declaration(right) == target,
             "unsupported accumulator update")
    if len(statements) == 3:
        result = children(statements[2])
        _require(statements[2].type == "return_statement" and len(result) == 1
                 and _name(result[0]) == total.text, "unsupported statement after range sum")


def _range(root, unit, loop, statements):
    # In this deliberately closed module the only possible name bindings are
    # the function, its plain parameters, the loop target and an optional total.
    fn, ir = unit.node, unit.ir
    _require(root.descendant_count <= 512 and root.end_byte <= 16384 and children(root) == [fn]
             and [n.type for n in parts(fn)] == ["def", "identifier", "parameters", ":", "block"],
             "expected one plain Python function")
    _name(fn.child_by_field_name("name"))
    args = children(fn.child_by_field_name("parameters"))
    params = {_name(arg) for arg in args}
    _require(len(params) == len(args) and not ir.reasons and not ir.bindings.issues and ir.graph is unit.cfg,
             "uncertain range binding or control flow")
    headers = ir.selected(loop)
    _require(len(headers) == 1 and ir.blocks[headers[0]]["kind"] == "loop"
             and ir.blocks[headers[0]]["reachable"] is True and ir.nodes[headers[0]].parent == loop,
             "unavailable range header")
    _require([n.type for n in parts(loop)] == ["for", "identifier", "in", "call", ":", "block"],
             "expected a simple range loop")
    target, call = loop.child_by_field_name("left"), loop.child_by_field_name("right")
    _require(_name(target) not in params and ir.bindings.declaration(target) == target)
    callee = call.child_by_field_name("function")
    args = call.child_by_field_name("arguments")
    _require(callee and callee.type == "identifier" and callee.text == b"range"
             and args and args.type == "argument_list", "expected direct built-in range")
    values = children(args)
    _require(1 <= len(values) <= 3, "expected one to three range arguments")
    numbers = [_integer(n) for n in values]
    start, stop = (0, numbers[0]) if len(numbers) == 1 else numbers[:2]
    step = numbers[2] if len(numbers) == 3 else 1
    _require(step != 0, "zero range step")
    _range_body(ir, loop, statements, target, params)
    count = _count(start, "<" if step > 0 else ">", stop, step)
    evidence = [dict(role=role, **position(site)) for role, site in (
        ("loop", loop), ("range", call), ("binding", target), ("body", loop.child_by_field_name("body")))]
    return dict(kind="iteration-count", status="finite", bounded=True, count=str(count),
                proof="builtin-range", complete=True, reasons=[], evidence=evidence)


def describe(flow, file: str, node: Node, unit) -> dict:
    """Count entries per activation. No limit is implied by the count alone."""
    try:
        _require(unit.lang == flow.ev.language_of(file) and unit.lang in {"python", "java"}
                 and isinstance(node, Node) and flow.ev.exact_node(file, *node.byte_range) == node
                 and enclosing(node) == unit.node, "unsupported loop scope or snapshot")
        _require(unit.node.descendant_count <= 8192 and unit.node.end_byte - unit.node.start_byte <= 262144,
                 "iteration unit limit exceeded")
        # A selected inner while can already have a proof, even if its outer
        # range has a body that this extension deliberately does not support.
        report = loops.describe(flow, file, node, unit)
        if not report["complete"]:
            if unit.lang == "python" and unit.node.type == "function_definition":
                statements = children(unit.node.child_by_field_name("body"))
                for loop in statements:
                    if loop.type == "for_statement" and (node == unit.node or contains(loop, node)):
                        return _range(flow.ev.root_of(file), unit, loop, statements)
            raise loops._Unknown(report["reasons"][0])
        finite = report["bounded"]
        result = dict(kind="iteration-count", complete=True, reasons=[], bounded=finite,
                      status="finite" if finite else "persistent", proof=report["proof"],
                      evidence=report["evidence"])
        if finite:
            result["count"] = str(_bounded(flow, unit, report))
        return result
    except loops._Unknown as exc:
        reason = str(exc)
    except ValueError:
        reason = "unsupported iteration graph"
    return dict(kind="iteration-count", complete=False, reasons=[reason], status="unknown",
                bounded=None, proof=None, evidence=[])


def check_budget(flow, file: str, node: Node, unit, *, maximum: int | str) -> dict:
    """Compare to an explicit inclusive limit. No user threshold is echoed."""
    if (type(maximum) is str and 1 <= len(maximum) <= 78 and maximum.isascii() and maximum.isdigit()
            and (maximum == "0" or not maximum.startswith("0"))):
        maximum = int(maximum)
    if type(maximum) is not int or not 0 <= maximum < 10 ** 78:
        raise ValueError("expected a nonnegative budget of at most 78 decimal digits")
    fact = describe(flow, file, node, unit)
    verdict = "unknown"
    if fact["complete"]:
        verdict = "within" if fact["bounded"] and int(fact["count"]) <= maximum else "exceeded"
    return dict(fact, verdict=verdict)
