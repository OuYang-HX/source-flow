"""Ordered visits following one explicit statement, on every modelled exit.

Use the structured transfer rules of exception_routes. One finite Boolean
valuation follows one path, including all applicable cleanups. The observation
is independent of any meaning attributed to an event by its caller.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
from itertools import product

from tree_sitter import Node

from .arguments import _at, _atom
from .binding_paths import _Locals
from .control_plus import _clause_body
from .direct_calls import Unresolved, _require, arguments, parameters
from .exception_routes import _Analysis, _NORMAL, _RETURN, _field, _one, _plain
from .model import children
from .predicates import declared, parts
from .py_bindings import _Unknown
from .structure import FUNCTIONS, enclosing, position


@dataclass(frozen=True, slots=True, repr=False)
class CompletionContract:
    """Select the trigger and one to four distinct, ordered subsequent visits."""
    file: str
    node: Node
    following: tuple[Node, ...]


_EXITS = ("fallthrough", "return", "throw")
_EVENTS = {"expression_statement", "local_variable_declaration", "return_statement",
           "raise_statement", "throw_statement", "pass_statement"}
_EXCLUDED = FUNCTIONS | {
    "for_statement", "enhanced_for_statement", "while_statement", "do_statement",
    "try_with_resources_statement", "with_statement", "yield", "await", "generator_expression",
    "synchronized_statement", "switch_expression", "match_statement", "class_definition",
    "class_declaration", "class_body", "global_statement", "nonlocal_statement",
}
_CALLS = "standalone calls terminate normally without side effects"


def _anchors(flow, file, node, unit, contract):
    _require(type(contract) is CompletionContract and type(contract.file) is str
             and type(file) is str and 0 < len(file) <= 512 and contract.file == file
             and isinstance(node, Node) and isinstance(contract.node, Node) and contract.node == node
             and type(contract.following) is tuple and 1 <= len(contract.following) <= 4,
             "expected an explicit ordered completion contract")
    ev = flow.ev
    _require(unit and unit.lang in {"java", "python"} and ev.language_of(file) == unit.lang
             and unit.node.descendant_count <= 2048
             and ev.exact_node(file, *unit.node.byte_range) == unit.node, "expected a current ordinary function")
    points = [node, *contract.following]
    for item in points:
        _require(isinstance(item, Node) and enclosing(item) == unit.node
                 and ev.exact_node(file, *item.byte_range) == item,
                 "expected events in one function and source tree")
        # A Python assignment or call can share its exact range with the
        # statement. Never lift a subexpression or a partial statement.
        parent = item.parent
        if parent and parent.type == "expression_statement" and item.byte_range == parent.byte_range:
            item = parent
        _require(item.type in _EVENTS and (item.type != "expression_statement" or
                 _one(item).type in {"assignment", "assignment_expression", "method_invocation", "call"}),
                 "expected a whole atomic statement")
    _require(len(set(points)) == len(points), "expected distinct event positions")
    return points


class _Paths(_Analysis):
    """Share lexical context and work limits. Reset all path-local state per input."""

    def __init__(self, flow, file, unit):
        super().__init__(flow, file, unit)
        self.formals = parameters(unit.node, unit.lang)
        _require(len(self.formals) <= 6, "Boolean input limit exceeded")
        if self.java:
            _require(b"\\u" not in flow.ev._data[file], "unsupported Unicode translation")
            _require(all(declared(p, "java") == "boolean" for p in self.formals),
                     "expected primitive Boolean parameters")
        else:
            for p in self.formals:
                if p.parent.type == "typed_parameter":
                    _require(_field(p.parent, "type").text == b"bool", "expected Boolean parameters")
        self.assumptions.append("all inputs are built-in Boolean values in parameter order")
        self.body = _field(unit.node, "body")
        self.function_name = self.name(_field(unit.node, "name"))
        pending = [self.body]
        while pending:
            part = pending.pop()
            _require(part.type not in _EXCLUDED, "unsupported repeated, deferred or nested control")
            pending.extend(children(part))
        self.calls = False
        self.call_locals = None

    def slot(self, node):
        name = self.name(node)
        if not self.java:
            return name
        slot = self.unit.bindings.declaration(node)
        _require(slot is not None, "expected a local declaration")
        return slot

    def value(self, expr, depth=0):
        """Only actual booleans can be guards. None marks an opaque literal."""
        self.charge(depth)
        expr = _atom(expr)
        kind = expr.type
        if kind in {"true", "false"}:
            return kind == "true"
        if _plain(expr):
            return None
        if kind == "identifier":
            key = self.slot(expr)
            _require(key in self.locals, "unconfirmed local value")
            return self.locals[key]
        _require(expr.child_count <= 16, "excessive condition syntax")
        tokens = parts(expr)
        if kind in {"unary_expression", "not_operator"}:
            _require(len(tokens) == 2 and tokens[0].type == ("!" if self.java else "not"),
                     "unsupported unary value")
            return not self.boolean(tokens[1], depth + 1)
        _require(kind in {"binary_expression", "boolean_operator", "comparison_operator"} and len(tokens) == 3,
                 "expected a Boolean expression or a literal")
        op = tokens[1].type
        left = self.boolean(tokens[0], depth + 1)
        if op in {"&&", "and"}:
            return left and self.boolean(tokens[2], depth + 1)
        if op in {"||", "or"}:
            return left or self.boolean(tokens[2], depth + 1)
        _require(op in {"==", "!="}, "unsupported Boolean operation")
        return (left == self.boolean(tokens[2], depth + 1)) == (op == "==")

    def boolean(self, expr, depth=0):
        value = self.value(expr, depth)
        _require(type(value) is bool, "unproved Boolean condition")
        return value

    def handle(self, clause, alias, ex, depth):
        if not self.java and alias:
            self.locals.pop(alias, None)
        result = super().handle(clause, alias, ex, depth)
        if not self.java and alias:
            # Python deletes this binding even if the handler reassigned it.
            self.locals.pop(alias, None)
        return result

    def store(self, target, expr):
        key = self.slot(target)
        value = self.value(expr)
        if self.java:
            _require((declared(key, "java") == "boolean") == (type(value) is bool)
                     and (key == target or key in self.locals), "unconfirmed primitive storage")
        else:
            self.aliases.pop(key, None)
        self.locals[key] = value

    def simple_write(self, node):
        if self.java and node.type == "local_variable_declaration":
            entries = node.children_by_field_name("declarator")
            _require(entries and _field(node, "type").type in {"boolean_type", "integral_type", "floating_point_type"},
                     "expected primitive local declaration")
            for d in entries:
                _require(not d.child_by_field_name("dimensions"), "unsupported local dimensions")
                self.store(_field(d, "name"), _field(d, "value"))
        else:
            expr = _one(node)
            if expr.type in {"call", "method_invocation"}:
                name = self.name(_field(expr, "name" if self.java else "function"))
                _require(name != self.function_name and not expr.child_by_field_name("object"),
                         "expected an ordinary standalone call")
                if not self.java:
                    # A future assignment or a handler alias deleted on exit
                    # also makes this a local. Normal call continuation cannot
                    # stand in for a successful lookup of the callee.
                    if self.call_locals is None:
                        self.call_locals = _Locals(self.unit.node).locals.keys()
                    _require(name not in self.call_locals, "uncertain local callee binding")
                for arg in arguments(expr, self.unit.lang):
                    self.value(arg)
                self.calls = True
                self.event("call", node)
                return
            _require(expr.type == ("assignment_expression" if self.java else "assignment")
                     and len(children(expr)) == 2 and (not self.java or _field(expr, "operator").type == "="),
                     "expected a simple assignment")
            self.store(_field(expr, "left"), _field(expr, "right"))
        self.event("write", node)

    def conditional(self, node, active, depth):
        selected = None
        for part in [node, *node.children_by_field_name("alternative")]:
            self.charge(depth)
            if part == node or part.type == "elif_clause":
                test = _field(part, "condition")
                taken = self.boolean(test)
                self.event("branch", test, taken=taken)
                if taken:
                    selected = _field(part, "consequence")
                    break
            else:
                # A Java else-if carries its own alternatives. Evaluate it
                # recursively, unlike the sibling elif clauses in Python.
                selected = _clause_body(part) if part.type == "else_clause" else part
                _require(selected, "missing branch")
                break
        return self.statement(selected, active, depth + 1) if selected else _NORMAL

    def statement(self, node, active, depth):
        if node.type == "if_statement":
            return self.conditional(node, active, depth)
        if node.type == "pass_statement":
            self.charge(depth)
            self.event("pass", node)
            return _NORMAL
        if node.type == "return_statement":
            self.charge(depth)
            if children(node):
                expr = _atom(_one(node))
                if expr.type != "identifier" or self.name(expr) not in self.aliases:
                    self.value(expr)
            self.event("return", node)
            return _RETURN
        return super().statement(node, active, depth)

    def paths(self):
        result, weight = [], 1
        keys = [self.slot(p) for p in self.formals]
        for inputs in product((False, True), repeat=len(keys)):
            self.steps, self.throws, self.aliases = [], {}, {}
            self.locals = dict(zip(keys, inputs, strict=True))
            end = self.block(self.body, None, 0)
            weight += 1 + len(self.steps)
            _require(weight <= 2048, "completion path evidence limit exceeded")
            completion = "fallthrough" if end == _NORMAL else end.kind
            result.append((inputs, self.steps, completion, self.describe_exception(end.exception)))
        if self.calls:
            self.assumptions.append(_CALLS)
        return result, self.assumptions, weight


class _Cache:
    """Snapshot-owned paths. No contract, name, source string or caller state in the values."""

    def __init__(self):
        self.results = OrderedDict()
        self.weight = 0

    def get(self, flow, file, unit):
        key = file, unit.node
        if key not in self.results:
            try:
                paths, assumptions, size = _Paths(flow, file, unit).paths()
                issue = None
            except (Unresolved, _Unknown) as ex:
                paths, assumptions, size, issue = [], [], 1, str(ex)
            self.results[key] = paths, assumptions, size, issue
            self.weight += size
            while self.weight > 4096 or len(self.results) > 32:
                self.weight -= self.results.popitem(last=False)[1][2]
        self.results.move_to_end(key)
        paths, assumptions, _, issue = self.results[key]
        if issue is not None:
            raise Unresolved(issue)
        return paths, assumptions


def _summary(total, ordered):
    status = ("unreachable" if total == 0 else "all" if ordered == total
              else "mixed" if ordered else "none")
    return dict(status=status, total=total, ordered=ordered)


def _observe(file, anchors, paths, assumptions):
    indices = {item.byte_range: i for i, item in enumerate(anchors)}
    executions, witnesses = [], {}
    counts = {key: [0, 0] for key in _EXITS}
    for inputs, steps, end, outgoing in paths:
        visited, state = [], 0
        for step in steps:
            offset = step["site"]["byteOffset"]
            if (item := indices.get((offset["start"], offset["end"]))) is not None:
                visited.append(item)
                if item == state:
                    state += 1
        if not state:
            continue
        counts[end][0] += 1
        counts[end][1] += int(state == len(anchors))
        executions.append(dict(inputs=list(inputs), events=visited, matched=state - 1,
                               completion=end, outgoingException=deepcopy(outgoing)))
        if (end, state) not in witnesses:
            witnesses[end, state] = dict(inputs=list(inputs), steps=deepcopy(steps))
    n = len(executions)
    status = _summary(n, sum(pair[1] for pair in counts.values()))["status"]
    return dict(complete=True, status=status, reasons=[], assumptions=list(assumptions),
                inputCount=len(paths), entered=n, skipped=len(paths) - n,
                exits={key: _summary(*values) for key, values in counts.items()},
                anchors=[_at(file, item) for item in anchors], executions=executions,
                witnesses=list(witnesses.values()))


def describe(flow, file: str, node: Node, unit, *, contract: CompletionContract | None = None) -> dict:
    """Classify the ordered suffix on each exit, conditional on visiting node."""
    result = dict(kind="completion-order", scope="current-function")
    if isinstance(node, Node):
        result.update(position(node))
    try:
        anchors = _anchors(flow, file, node, unit, contract)
        cache = getattr(flow, "_completion_order_cache", None)
        if cache is None:
            cache = flow._completion_order_cache = _Cache()
        result.update(_observe(file, anchors, *cache.get(flow, file, unit)))
        return result
    except Unresolved as ex:
        reason = str(ex)
    except (ValueError, OverflowError, RecursionError):
        reason = "incomplete or excessive completion order"
    return dict(result, complete=False, status="unknown", reasons=[reason], assumptions=[],
                inputCount=None, entered=None, skipped=None, exits={}, anchors=[], executions=[], witnesses=[])
