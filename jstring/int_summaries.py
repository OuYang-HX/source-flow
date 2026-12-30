"""Exact Java int return and operation summaries over an explicit small input box."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
import operator
import re

from tree_sitter import Node

from .model import children
from .structure import position


@dataclass(frozen=True, slots=True, repr=False)
class IntSummaryContract:
    """One inclusive interval per int parameter, bound to this exact declaration."""
    file: str
    node: Node
    intervals: tuple[tuple[int, int], ...]


_COMPARE = {"==": operator.eq, "!=": operator.ne, "<": operator.lt,
            "<=": operator.le, ">": operator.gt, ">=": operator.ge}
_MATH = {"+": operator.add, "-": operator.sub, "*": operator.mul}
_SHAPE = "expected ordinary static int methods in one isolated Java class"
_BODY = "expected simple int declarations, comparisons and returns"
_EXPR = "unsupported integer expression"
_CALL = "unconfirmed direct static int call"
_DOMAIN = "expected one closed int interval per parameter"
# The grammar can produce identifier nodes even in positions where JLS 3.8
# rules out a reserved keyword or a literal.
_RESERVED = frozenset(
    b"boolean byte char double float int long short void true false null "
    b"abstract class enum extends final implements import interface native "
    b"package private protected public static strictfp synchronized transient volatile "
    b"assert break case catch continue default do else finally for if return switch "
    b"throw throws try while instanceof new super this const goto _".split()
)


class _Unknown(ValueError):
    pass


def _require(ok, reason):
    if not ok:
        raise _Unknown(reason)


def _at(file, node):
    return dict(file=file, **position(node))


def _name(node):
    _require(node and node.type == "identifier" and re.fullmatch(rb"[A-Za-z_][A-Za-z0-9_]{0,62}", node.text)
             and node.text not in _RESERVED,
             "unsupported identifier spelling")
    return node.text


def _parts(node, expected, allow=()):
    fields = children(node)
    modifiers = []
    if fields and fields[0].type == "modifiers":
        modifiers = [p.type for p in fields.pop(0).children if not p.is_extra]
    unique = set(modifiers)
    _require([p.type for p in fields] == expected and unique <= set(allow)
             and len(unique) == len(modifiers) and len(unique & {"public", "protected", "private"}) <= 1,
             _SHAPE)
    return fields, modifiers


def _bind(flow, file, node, unit, contract):
    _require(type(file) is str and len(file) <= 512 and type(contract) is IntSummaryContract
             and type(contract.file) is str and contract.file == file
             and isinstance(node, Node) and node.type == "method_declaration"
             and isinstance(contract.node, Node) and node == contract.node,
             "explicit input contract at the selected method required")
    ev = flow.ev
    _require(unit and unit.node == node and unit.lang == "java" and ev.language_of(file) == "java"
             and len(ev._roots) == 1 and not ev._errors and ev.exact_node(file, *node.byte_range) == node, _SHAPE)
    root = ev.root_of(file)
    _require(root and not root.has_error and len(ev._data[file]) <= 32768 and root.descendant_count <= 4096
             and b"\\u" not in ev._data[file], "unsupported or oversized Java source")
    top = children(root)
    _require(len(top) == 1 and top[0].type == "class_declaration" and node.parent.parent == top[0], _SHAPE)
    fields, _ = _parts(top[0], ["identifier", "class_body"], {"public", "final"})
    _require(_name(fields[0]) not in {b"permits", b"record", b"sealed", b"var", b"yield"}, _SHAPE)
    members = children(fields[1])
    _require(1 <= len(members) <= 12 and all(m.type == "method_declaration" for m in members), _SHAPE)
    methods = {_name(m.child_by_field_name("name")): m for m in members}
    _require(len(methods) == len(members), "overloaded or duplicate method names")
    return methods


def _ranges(contract, params):
    pairs = contract.intervals
    _require(type(pairs) is tuple and len(pairs) == len(params) <= 4, _DOMAIN)
    dimensions = []
    size = 1
    for pair in pairs:
        _require(type(pair) is tuple and len(pair) == 2 and type(pair[0]) is type(pair[1]) is int
                 and -(1 << 31) <= pair[0] <= pair[1] < (1 << 31), _DOMAIN)
        size *= pair[1] - pair[0] + 1
        _require(size <= 128, "integer input product limit exceeded")
        dimensions.append(range(pair[0], pair[1] + 1))
    return dimensions, size


def _single(edge):
    _require(len(edge) == 1 and edge[0][1] == "next" and edge[0][0] > 1, _BODY)
    return edge[0][0]


class _Method:
    def __init__(self, unit, methods, depth):
        from .direct_calls import parameters

        self.unit, self.depth, self.height = unit, depth, 0
        method = unit.node
        _require(method.descendant_count <= 1024, "integer method size limit exceeded")
        fields, modifiers = _parts(method, ["integral_type", "identifier", "formal_parameters", "block"],
                                   {"static", "private", "public", "protected", "final"})
        _require(fields[0].text == b"int" and "static" in modifiers, _SHAPE)
        self.params = parameters(method, "java")
        _require(len(self.params) <= 4, _DOMAIN)
        for slot in self.params:
            parts, _ = _parts(slot.parent, ["integral_type", "identifier"], {"final"})
            _require(parts[0].text == b"int", _SHAPE)
        ir = unit.ir
        _require(not ir.reasons and tuple(ir.params) == self.params and len(ir.slots) <= 32
                 and len(ir.blocks) <= 64 and ir.bindings is unit.bindings, _BODY)
        names = {_name(slot) for slot in ir.slots}
        _require(len(names) == len(ir.slots) and names.isdisjoint(methods),
                 "shadowed local or method name")
        self.first = _single(ir.succ[0])
        self.steps = {}


@dataclass(frozen=True, slots=True)
class _Term:
    op: str
    item: int | Node
    operands: tuple[_Term, ...] = ()


class _Query:
    """Preflight all syntactic callees. Keep argument-specific summaries local."""
    def __init__(self, flow, file, methods):
        from .conversions import _JAVA
        from .typed_calls import TypedCalls

        _require(isinstance(flow.resolver, TypedCalls) and flow.resolver.ev is flow.ev, _CALL)
        self.flow, self.file, self.methods = flow, file, methods
        self.widths = _JAVA
        self.plans, self.callees, self.sites = {}, {}, {}
        self.active = set()
        self.remaining, self.branches, self.calls = 32768, 16, 24
        self.memo = {}
        self.visits = 0

    def spend(self, amount=1):
        self.remaining -= amount
        _require(self.remaining >= 0, "integer summary work limit exceeded")

    def site(self, node, kind, op=None, target=None):
        _require(node not in self.sites and len(self.sites) < 64, "integer evidence limit exceeded")
        row = dict(kind=kind, op=op, **_at(self.file, node))
        if target is not None:
            row["target"] = _at(self.file, target)
        self.sites[node] = row, []

    def plan(self, unit, depth=0):
        method = unit.node
        _require(depth <= 6 and method not in self.active, "recursive or deep integer call")
        if method in self.plans:
            plan = self.plans[method]
            _require(depth + plan.height <= 6, "integer call depth limit exceeded")
            return plan
        self.active.add(method)
        self.spend(method.descendant_count)
        plan = _Method(unit, self.methods, depth)
        ir = unit.ir
        for i in range(2, len(ir.blocks)):
            owner, edges, kind = ir.nodes[i], ir.succ[i], ir.blocks[i]["kind"]
            _require(ir.blocks[i]["reachable"] is True, "structurally unreachable Java statement")
            if kind == "branch":
                self.branches -= 1
                _require(self.branches >= 0, "integer branch limit exceeded")
                arms = {label: dest for dest, label in edges}
                _require(len(edges) == 2 and arms.keys() == {"true", "false"} and min(arms.values()) > 1, _BODY)
                plan.steps[i] = kind, self.term(plan, owner, test=True), arms["true"], arms["false"]
            elif kind == "return":
                exprs = children(owner)
                _require(len(exprs) == 1 and edges == [(1, "return")], _BODY)
                self.site(owner, "return")
                plan.steps[i] = kind, self.term(plan, exprs[0]), owner, None
            else:
                _require(kind == "statement" and owner.type == "local_variable_declaration"
                         and owner.parent.type == "block", _BODY)
                fields, _ = _parts(owner, ["integral_type", "variable_declarator"], {"final"})
                slot = fields[1].child_by_field_name("name")
                value = fields[1].child_by_field_name("value")
                _require(fields[0].text == b"int" and slot in ir.slots and value
                         and not fields[1].child_by_field_name("dimensions"), _BODY)
                plan.steps[i] = kind, self.term(plan, value), slot, _single(edges)
        self.active.remove(method)
        self.plans[method] = plan
        return plan

    def term(self, plan, node, depth=0, *, test=False):
        _require(node and depth <= 32, _EXPR)
        self.spend()
        kind, get = node.type, node.child_by_field_name
        if kind == "parenthesized_expression":
            items = children(node)
            _require(len(items) == 1, _EXPR)
            return self.term(plan, items[0], depth + 1, test=test)
        if kind == "binary_expression":
            op = get("operator").type
            _require(op in (_COMPARE if test else _MATH), _EXPR)
            self.site(node, "branch" if test else "arithmetic", op)
            return _Term(op, node, (self.term(plan, get("left"), depth + 1),
                                    self.term(plan, get("right"), depth + 1)))
        _require(not test, _EXPR)
        if kind == "identifier":
            _name(node)
            slot = plan.unit.bindings.declaration(node)
            _require(slot and (slot in plan.params or slot.parent.type == "variable_declarator"
                               and slot.parent.end_byte <= node.start_byte), "unconfirmed initialized local")
            return _Term("read", slot)
        if kind == "method_invocation":
            self.calls -= 1
            _require(self.calls >= 0 and node.descendant_count <= 256, "integer call site limit exceeded")
            _require(not get("object") and not get("type_arguments"), _CALL)
            name = _name(get("name"))
            target = self.methods.get(name)
            _require(target and name != b"yield", _CALL)
            resolved = self.flow.resolver.resolve(self.file, node)
            _require(resolved.file == self.file and resolved.unit == target, _CALL)
            unit = self.flow.unit_for(target, "java")
            _require(unit and unit.node == target and unit.lang == "java", _CALL)
            sub = self.plan(unit, plan.depth + 1)
            _require(resolved.params == sub.params and len(resolved.arguments) == len(sub.params)
                     and tuple(children(get("arguments"))) == resolved.arguments, _CALL)
            plan.height = max(plan.height, sub.height + 1)
            self.site(node, "call", target=target.child_by_field_name("name"))
            self.callees[node] = sub
            return _Term("call", node, tuple(self.term(plan, a, depth + 1) for a in resolved.arguments))
        if kind == "cast_expression":
            hint = get("type")
            _require(hint and hint.type == "integral_type" and hint.text in {b"byte", b"short", b"char"}
                     and children(node) == [hint, get("value")], _EXPR)
            op = hint.text.decode()
            self.site(node, "cast", op)
            return _Term(op, node, (self.term(plan, get("value"), depth + 1),))
        negative = kind == "unary_expression"
        if negative:
            _require(get("operator") and get("operator").type == "-", _EXPR)
            node = get("operand")
        _require(node and node.type == "decimal_integer_literal"
                 and re.fullmatch(rb"0|[1-9][0-9]{0,9}", node.text), _EXPR)
        number = (-1 if negative else 1) * int(node.text)
        _require(-(1 << 31) <= number < (1 << 31), "literal outside Java int")
        return _Term("literal", number)

    def reduce(self, value, name):
        target = self.widths[name]
        if target.lower <= value <= target.upper:
            return value
        # Use the same low-bit projection as the fixed-width conversion
        # fact. The mathematical result may itself be wider than an int.
        from .conversions import _points
        return _points(None, [value]).cast(target).spans[0][0]

    def value(self, term, env, trace):
        self.spend()
        op, item = term.op, term.item
        if op == "literal":
            return item
        if op == "read":
            _require(item in env, "missing local value on this path")
            return env[item]
        args = tuple(self.value(t, env, trace) for t in term.operands)
        if op == "call":
            raw, nested = self.invoke(self.callees[item], args)
            _require(len(trace) + len(nested) < 256, "integer trace limit exceeded")
            trace.extend(nested)
            result = raw
        elif op in _COMPARE:
            raw = result = _COMPARE[op](*args)
        elif op in _MATH:
            raw = _MATH[op](*args)
            result = self.reduce(raw, "int")
        else:
            raw = args[0]
            result = self.reduce(raw, op)
        trace.append((item, raw, result))
        _require(len(trace) <= 256, "integer trace limit exceeded")
        return result

    def invoke(self, plan, args):
        key = plan.unit.node, args
        if key in self.memo:
            result, trace, cost = self.memo[key]
            # Charge the full work and replay each observation on a hit.
            # Memoization must not change multiplicities or budget outcomes.
            self.spend(cost)
            return result, trace
        budget = self.remaining
        self.spend()
        env = dict(zip(plan.params, args, strict=True))
        block, trace = plan.first, []
        for _ in range(len(plan.steps)):
            kind, term, first, second = plan.steps[block]
            value = self.value(term, env, trace)
            if kind == "branch":
                block = first if value else second
            elif kind == "statement":
                env[first] = value
                block = second
            else:
                _require(len(trace) < 256, "integer trace limit exceeded")
                trace.append((first, value, value))
                _require(len(self.memo) < 512, "integer method state limit exceeded")
                frozen = tuple(trace)
                self.memo[key] = value, frozen, budget - self.remaining
                return value, frozen
        raise _Unknown("cyclic or incomplete integer path")

    def summarize(self, plan, dimensions):
        values = set()
        for args in product(*dimensions):
            result, trace = self.invoke(plan, args)
            self.visits += len(trace)
            _require(self.visits <= 8192, "integer observation limit exceeded")
            values.add(result)
            for node, raw, actual in trace:
                self.sites[node][1].append((raw, actual))
        return sorted(values), [_site(*self.sites[n]) for n in sorted(self.sites, key=lambda n: n.byte_range)]


def _bounds(values):
    if not values:
        return None
    from .conversions import _range
    return _range(min(values), max(values))


def _site(info, visits):
    count = len(visits)
    row = dict(info, visits=count)
    if row["kind"] == "branch":
        yes = sum(v for _, v in visits)
        row.update(true=yes, false=count - yes)
    else:
        row["result"] = _bounds([v for _, v in visits])
        if row["kind"] in {"arithmetic", "cast"}:
            changed = sum(m != v for m, v in visits)
            status = ("unreachable" if not count else "all" if not changed else
                      "none" if changed == count else "some")
            row.update(math=_bounds([m for m, _ in visits]), changed=changed, preservation=status)
    return row


def describe(flow, file: str, node: Node, unit, *, contract: IntSummaryContract | None = None) -> dict:
    """Return exact values and local bounds conditional on the supplied interval product."""
    location = position(node) if isinstance(node, Node) else {}
    try:
        methods = _bind(flow, file, node, unit, contract)
        dimensions, size = _ranges(contract, children(node.child_by_field_name("parameters")))
        query = _Query(flow, file, methods)
        root = query.plan(unit)
        _require(len(root.params) == len(dimensions), _DOMAIN)
        values, sites = query.summarize(root, dimensions)
    except (ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, _Unknown) else "unconfirmed Java integer summary"
        return dict(kind="int-summaries", **location, complete=False, status="unknown", reasons=[reason],
                    assumptions=[], inputs=None, values=[], parameters=[], sites=[])
    return dict(kind="int-summaries", **location, complete=True, status="exact", reasons=[],
                inputs=size, values=values, parameters=[_at(file, slot) for slot in root.params],
                assumptions=["Java SE 21 primitive integer semantics", "ordinary calls to isolated static methods",
                             "full Cartesian product of the supplied closed intervals"], sites=sites)
