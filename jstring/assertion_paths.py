"""Finite Boolean arrivals at one Java or Python assert statement.

Compare two explicit language scenarios up to the selected source position.
Failure leaves this ordinary function. An enclosing caller may handle it.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from types import SimpleNamespace

from tree_sitter import Node

from .control import ControlFlow
from .direct_calls import parameters
from .guard_values import expect
from .guards import _Paths, _partition
from .ir import Instructions
from .model import children
from .predicates import declared, parts
from .structure import enclosing, position


@dataclass(frozen=True, slots=True, repr=False)
class AssertionContract:
    """Permitted complete Boolean input vectors in parameter declaration order."""
    file: str
    node: Node
    inputs: tuple[tuple[bool, ...], ...]


_OUTCOMES = ("passed", "stopped", "skipped", "earlierStop", "returned", "bypassed")
_ASSUMPTIONS = {
    "python": ("Python 3.13 with built-in __debug__ and AssertionError",
               "all actual arguments are built-in bool values", "disabled mode omits assertions as with -O"),
    "java": ("Java SE 21 after class initialization", "all actual arguments are primitive booleans",
             "one assertion status for the declaring class"),
}
_COMMON = ("ordinary evaluation and AssertionError construction", "stop means leaving this function at failure")
_SHAPE = "expected ordinary acyclic Boolean statements"
_EXPR = "expected a pure local Boolean expression"
_EDGES = "unconfirmed assertion control flow"
_DOMAIN = "expected distinct complete Boolean input rows"


def _ordinary(node, expected, permitted):
    fields = children(node)
    modifiers = []
    if fields and fields[0].type == "modifiers":
        modifiers = [t.type for t in parts(fields.pop(0))]
    expect([t.type for t in fields] == expected and len(modifiers) == len(set(modifiers))
           and set(modifiers) <= permitted, _SHAPE)
    return modifiers


def _java_declarations(unit, formals):
    fn = unit.node
    _ordinary(fn.parent.parent, ["identifier", "class_body"], {"public", "final"})
    _ordinary(fn, ["void_type", "identifier", "formal_parameters", "block"],
              {"public", "protected", "private", "static", "final"})
    fixed = {slot for slot in formals if _ordinary(slot.parent, ["boolean_type", "identifier"], {"final"})}
    expect(all(not writes for slot, _, _, writes in unit.bindings.references() if slot in fixed),
           "write to a final parameter")
    # A Java local cannot redeclare an enclosing local or parameter. Reusing
    # a name in disjoint sibling blocks is allowed.
    ends = {}
    for slot, name, scope, _ in sorted(unit.bindings.locals_in_order(), key=lambda item: item[0].start_byte):
        expect(ends.get(name, 0) <= slot.start_byte, "overlapping local declarations")
        ends[name] = scope.end_byte


def _scope(ev, file, node, unit):
    expect(type(file) is str and len(file) <= 512 and isinstance(node, Node)
           and node.type == "assert_statement" and unit and unit.lang in _ASSUMPTIONS
           and ev.language_of(file) == unit.lang and ev.exact_node(file, *node.byte_range) == node,
           "select a complete Java or Python assertion")
    root = ev.root_of(file)
    fn = unit.node
    expect(root and not root.has_error and fn == enclosing(node)
           and ev.exact_node(file, *fn.byte_range) == fn, "assertion outside a complete function")
    expect(len(ev._data[file]) <= 16384 and root.descendant_count <= 2048, "assertion source limit exceeded")
    _name(fn.child_by_field_name("name"))
    if unit.lang == "java":
        expect(b"\\u" not in ev._data[file] and fn.type == "method_declaration"
               and fn.parent.type == "class_body" and fn.parent.parent.type == "class_declaration"
               and children(fn.parent) == [fn] and children(root) == [fn.parent.parent], _SHAPE)
    else:
        from .units_of_text import _header
        expect(_header(root), "unsupported Python source encoding")
        hint = fn.child_by_field_name("return_type")
        expect(fn.type == "function_definition" and children(root) == [fn]
               and (hint is None or hint.text == b"None"), _SHAPE)
    formals = parameters(fn, unit.lang)
    expect(len(formals) <= 8, "expected at most eight Boolean parameters")
    if unit.lang == "java":
        _java_declarations(unit, formals)
    for slot in formals:
        _name(slot)
        if unit.lang == "python" and slot.parent.type == "typed_parameter":
            hint = slot.parent.child_by_field_name("type")
            expect(hint and hint.text == b"bool", _SHAPE)
    return formals


def _domain(contract, file, node, count):
    if contract is None:
        return (1 << (1 << count)) - 1, "all-boolean-inputs"
    expect(type(contract) is AssertionContract and type(contract.file) is str and contract.file == file
           and isinstance(contract.node, Node) and contract.node == node,
           "expected an assertion input contract at this selection")
    rows = contract.inputs
    expect(type(rows) is tuple and 1 <= len(rows) <= 1 << count, _DOMAIN)
    mask = 0
    for row in rows:
        expect(type(row) is tuple and len(row) == count and all(type(x) is bool for x in row), _DOMAIN)
        index = sum(1 << i for i, value in enumerate(row) if value)
        expect(not mask & (1 << index), _DOMAIN)
        mask |= 1 << index
    return mask, "explicit-boolean-inputs"


def _name(node):
    expect(node and node.type == "identifier" and re.fullmatch(rb"[A-Za-z_][a-zA-Z_0-9]{0,63}", node.text)
           and node.text not in {b"__debug__", b"AssertionError"}, "unsupported local name")


def _boolean(expr, unit, depth=0):
    """Admit only Boolean syntax, even on arms skipped by short-circuiting."""
    expect(expr and depth <= 32 and expr.child_count <= 16, _EXPR)
    lang = unit.lang
    if expr.type in {"true", "false"}:
        return
    if expr.type == "identifier":
        _name(expr)
        slot = unit.bindings.declaration(expr)
        expect(slot and (lang == "python" or declared(slot, lang) == "boolean"), _EXPR)
        return
    tokens = parts(expr)
    if expr.type == "parenthesized_expression":
        expect(len(tokens) == 3 and tokens[0].type == "(" and tokens[2].type == ")", _EXPR)
    elif expr.type in {"unary_expression", "not_operator"}:
        expect(len(tokens) == 2 and tokens[0].type == ("!" if lang == "java" else "not"), _EXPR)
    else:
        operators = {"&&", "||", "==", "!="} if lang == "java" else {"and", "or", "==", "!="}
        expect(expr.type in {"binary_expression", "boolean_operator", "comparison_operator"}
               and len(tokens) == 3 and tokens[1].type in operators, _EXPR)
        _boolean(tokens[0], unit, depth + 1)
        return _boolean(tokens[2], unit, depth + 1)
    _boolean(tokens[1], unit, depth + 1)


def _statement(node, unit):
    if node.type == "assert_statement":
        items = children(node)
        expect(len(items) in {1, 2}, "ambiguous assertion")
        if len(items) == 2:
            detail = items[1]
            expected = "string_literal" if unit.lang == "java" else "string"
            expect(detail.type == expected and detail.end_byte - detail.start_byte <= 128
                   and re.fullmatch(rb"""(["'])[a-zA-Z0-9 !?,._-]*\1""", detail.text),
                   "unsupported assertion detail")
        _boolean(items[0], unit)
        return
    if node.type in {"return_statement", "pass_statement"}:
        expect(not children(node), _SHAPE)
        return
    if node.type == "local_variable_declaration" and unit.lang == "java":
        fields = children(node)
        expect([x.type for x in fields] == ["boolean_type", "variable_declarator"], _SHAPE)
        assignment = fields[1]
    else:
        items = children(node)
        expect(node.type == "expression_statement" and len(items) == 1
               and items[0].type in {"assignment", "assignment_expression"}, _SHAPE)
        assignment = items[0]
    tokens = parts(assignment)
    expect(len(tokens) == 3 and tokens[1].type == "=", _SHAPE)
    _name(tokens[0])
    _boolean(tokens[2], unit)


class _AssertionFlow(ControlFlow):
    """Private statement view. The two modes split at assert during traversal."""
    _opaque = ControlFlow._opaque - {"assert_statement"}

    def block_nodes(self):
        # Expose just the checked expression for the existing IR's read
        # accounting. The validated literal detail contains no local reads.
        return tuple(children(n)[0] if n.type == "assert_statement" else n
                     for n in super().block_nodes())


def _prepare(flow, file, node, unit):
    graph = _AssertionFlow(unit.node, unit.lang)
    report = graph.describe(node)
    expect(report["complete"] and len(report["blocks"]) <= 128, _EDGES)
    owners = ControlFlow.block_nodes(graph)
    target = report["selectedBlock"]
    expect(target is not None and owners[target] == node, "unconfirmed assertion block")
    for block, owner in zip(report["blocks"], owners, strict=True):
        kind = block["kind"]
        if kind == "branch":
            _boolean(owner, unit)
        elif kind in {"return", "statement"}:
            _statement(owner, unit)
        else:
            expect(kind in {"entry", "exit"}, _SHAPE)
    local = SimpleNamespace(node=unit.node, lang=unit.lang, cfg=graph, bindings=unit.bindings)
    local.ir = Instructions(local)
    return _Paths(file, local, flow), owners, target


def _split(paths, values, active):
    expect(all(kind is bool for kind, _ in values), _EXPR)
    yes, no = _partition(values, paths.lang)
    expect((yes | no) == active and not yes & no, "incomplete Boolean row partition")
    return yes, no


def _witness(file, outcome, count, first, trail):
    # The linked trail shares prefix storage between branches. Resolve a
    # value only for the representative input bit selected at the end.
    row = first.bit_length() - 1
    steps = []
    while trail is not None:
        role, node, mask, trail = trail
        value = None if mask is None else bool(first & mask)
        steps.append(dict(kind=role, file=file, **position(node), value=value))
    return dict(outcome=outcome, arguments=[bool(row & (1 << i)) for i in range(count)],
                path=steps[::-1])


def _mode(paths, owners, target, permitted, initial, *, enabled, scalar_writes=False):
    ir = paths.ir
    outcomes = dict.fromkeys(_OUTCOMES, 0)
    examples = {}
    visited = [0] * len(ir.blocks)
    assigned = 0

    def finish(result, mask, trail):
        nonlocal assigned
        if not mask:
            return
        expect(not assigned & mask, "overlapping assertion outcomes")
        assigned |= mask
        outcomes[result] |= mask
        bit = mask & -mask
        if result not in examples or bit < examples[result][0]:
            examples[result] = bit, trail

    # Each bit follows one concrete branch outcome. The same row cannot
    # revisit a block in this acyclic fragment, even after a local write.
    work = [(0, permitted, dict(initial), None)]
    while work:
        i, active, env, trail = work.pop()
        paths.spend()
        expect(not visited[i] & active, "cyclic assertion path")
        visited[i] |= active
        kind, owner = ir.blocks[i]["kind"], owners[i]
        if kind == "exit":
            finish("bypassed", active, trail)
            continue
        if kind == "return":
            paths.note("return", owner)
            finish("returned", active, ("return", owner, None, trail))
            continue
        if kind == "branch":
            paths.note("condition", owner)
            yes, no = _split(paths, paths.evaluate(owner, env, active), active)
            trail = ("condition", owner, yes, trail)
            dest = {label: block for block, label in ir.succ[i]}
            expect(len(ir.succ[i]) == 2 and dest.keys() == {"true", "false"}, _EDGES)
            if yes:
                paths.spend(len(env) if no else 1)
                work.append((dest["true"], yes, dict(env) if no else env, trail))
            if no:
                work.append((dest["false"], no, env, trail))
            continue

        expect(len(ir.succ[i]) == 1 and ir.succ[i][0][1] == "next", _EDGES)
        if owner.type == "assert_statement":
            paths.note("assertion", owner)
            if enabled:
                yes, no = _split(paths, paths.evaluate(ir.nodes[i], env, active), active)
                trail = ("assert", owner, yes, trail)
                if i == target:
                    finish("passed", yes, trail)
                    finish("stopped", no, trail)
                    continue
                finish("earlierStop", no, trail)
                active = yes
            else:
                # Disabled assertions have no evaluation, including the detail.
                trail = ("assert", owner, None, trail)
                if i == target:
                    finish("skipped", active, trail)
                    continue
        elif kind == "statement" and owner.type != "pass_statement":
            code = ir.code[i]
            expect(len(code) == 1 and code[0].action.kind == "bind", _SHAPE)
            paths.store(code[0], env, active)
            values = env.get(code[0].slot)
            if scalar_writes and (not values or any(k is not bool for k, _ in values)):
                # Do not serialize scalar contents or coerce them to Boolean.
                yes = None
            else:
                yes, _ = _split(paths, values, active)
            trail = ("write", owner, yes, trail)
        if active:
            work.append((ir.succ[i][0][0], active, env, trail))

    expect(assigned == permitted, "incomplete assertion outcomes")
    counts = {key: mask.bit_count() for key, mask in outcomes.items()}
    rows = {key: [i for i in range(paths.worlds) if mask & (1 << i)] for key, mask in outcomes.items()}
    witnesses = [_witness(paths.file, key, len(ir.params), *examples[key])
                 for key in _OUTCOMES if key in examples]
    checked = counts["passed"] + counts["stopped"]
    reached = checked + counts["skipped"]
    verdict = ("unreachable" if not reached else "skipped" if not enabled else
               "mixed" if counts["passed"] and counts["stopped"] else
               "always-pass" if counts["passed"] else "always-stop")
    return dict(verdict=verdict, reached=reached, checked=checked, counts=counts, rows=rows, witnesses=witnesses)


def _unknown():
    return dict(verdict="unknown", reached=None, checked=None, rows={}, counts={}, witnesses=[])


def describe(flow, file: str, node: Node, unit, *, contract: AssertionContract | None = None) -> dict:
    """Compute both modes. Review summaries should omit each mode's rows and witnesses."""
    location = position(node) if isinstance(node, Node) else {}
    try:
        formals = _scope(flow.ev, file, node, unit)
        permitted, domain = _domain(contract, file, node, len(formals))
        paths, owners, target = _prepare(flow, file, node, unit)
        universe, initial = paths.signature()
        expect(permitted & universe == permitted, _DOMAIN)
        enabled = _mode(paths, owners, target, permitted, initial, enabled=True)
        disabled = _mode(paths, owners, target, permitted, initial, enabled=False)
    except (ValueError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "assertion nesting limit exceeded"
        return dict(kind="assertion-paths", **location, complete=False, reasons=[reason],
                    assumptions=[], parameters=[], inputs=None, universe=None, domain="unknown",
                    enabled=_unknown(), disabled=_unknown())
    return dict(kind="assertion-paths", **location, complete=True, reasons=[], domain=domain,
                parameters=[dict(file=file, **position(p)) for p in formals],
                inputs=permitted.bit_count(), universe=paths.worlds,
                assumptions=list(_ASSUMPTIONS[unit.lang] + _COMMON), enabled=enabled, disabled=disabled)
