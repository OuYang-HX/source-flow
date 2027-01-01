"""Structural sources at entry to a plain C++ call in a straight-line function."""
from __future__ import annotations

import re
from typing import NamedTuple

from tree_sitter import Node

from .decision_errors import Exhausted, Unsupported
from .predicates import parts


class Origin(NamedTuple):
    leaves: tuple[Node, ...]
    reads: tuple[Node, ...]
    writes: tuple[Node, ...]
    aliases: tuple[Node, ...]


class _Binding(NamedTuple):
    slot: Node
    kind: bytes
    links: tuple[Node, ...] = ()


_BINARY = {"+", "-", "*", "/", "%", "<<", ">>", "&", "|", "^",
           "<", ">", "<=", ">=", "==", "!="}
_INTEGER = re.compile(rb"[+-]?(?:0[xX][a-fA-F0-9]+|0[bB][01]+|0[0-7]*|[1-9][0-9]*)")


def literal_kind(node):
    """Identify a written leaf without inferring its type width or value."""
    if node.type in {"true", "false"} and node.text in {b"true", b"false"}:
        return "boolean"
    if node.type == "number_literal" and node.end_byte - node.start_byte <= 128 and _INTEGER.fullmatch(node.text):
        return "integer"
    return None


def _check(ok, reason="unsupported scalar alias syntax"):
    if not ok:
        raise Unsupported(reason)


def _limit(ok):
    if not ok:
        raise Exhausted("scalar alias analysis limit exceeded")


def _name(node):
    _check(node.type == "identifier" and node.end_byte - node.start_byte <= 128
           and re.fullmatch(rb"[A-Za-z_][A-Za-z_0-9]*", node.text), "expected plain scalar name")
    return node.text


def _inner(node):
    for _ in range(49):
        if node.type != "parenthesized_expression":
            return node
        group = parts(node)
        _check(len(group) == 3 and group[0].type == "(" and group[-1].type == ")")
        node = group[1]
    raise Exhausted("scalar reference depth limit exceeded")


def _items(node, kind):
    _check(node.type == kind)
    tokens = parts(node)
    _check(len(tokens) >= 2 and tokens[0].type == "(" and tokens[-1].type == ")")
    middle = tokens[1:-1]
    _check(not middle or len(middle) % 2 and all(t.type == "," for t in middle[1::2]))
    _limit(len(middle) <= 63)
    return tuple(middle[::2])


def _scalar(node):
    _check(node.type == "primitive_type" and node.text in {b"int", b"bool"})
    return node.text


def _origin(events):
    _check(events, "unconfirmed scalar source after call")
    return Origin(*(tuple(sorted((node for tag, node in events if tag == role),
                                 key=lambda n: n.start_byte)) for role in Origin._fields))


class _State:
    def __init__(self, spend):
        self.spend = spend
        self.names = {}
        self.values = {}  # Missing means uninitialized. None means possibly changed by a call.
        self.exposed = set()

    def merge(self, *groups):
        if None in groups:
            return None
        cost = sum(map(len, groups))
        if self.spend is not None:
            self.spend(cost)
        events = frozenset().union(*groups)
        _limit(len(events) <= 128)
        return events

    def bind(self, node, binding):
        _limit(len(self.names) < 64)
        name = _name(node)
        _check(name not in self.names, "ambiguous scalar declaration")
        self.names[name] = binding

    def lookup(self, node):
        binding = self.names.get(_name(node))
        _check(binding is not None, "unknown scalar name")
        return binding

    @staticmethod
    def header(owner):
        tokens = parts(owner)
        if tokens and tokens[0].type == "storage_class_specifier" and tokens[0].text == b"static":
            tokens = tokens[1:]
        _check(len(tokens) == 3 and tokens[0].type == "primitive_type"
               and tokens[0].text in {b"int", b"bool", b"void"}
               and tokens[1].type == "function_declarator" and tokens[2].type == "compound_statement")
        head = parts(tokens[1])
        _check(len(head) == 2)
        _name(head[0])
        return head[0], _items(head[1], "parameter_list"), tokens[2]

    def signature(self, owner):
        _, params, body = self.header(owner)
        for param in params:
            fields = parts(param)
            _check(param.type == "parameter_declaration" and len(fields) == 2)
            hint, name = fields
            self.bind(name, _Binding(name, _scalar(hint)))
            self.values[name] = frozenset({("leaves", name)})
        return body

    def write(self, name, expr):
        binding = self.lookup(name)
        value = self.expr(expr)
        self.values[binding.slot] = self.merge(value, (("writes", name),),
                                               tuple(("aliases", n) for n in binding.links))

    def declare(self, fields):
        _check(len(fields) == 3 and fields[-1].type == ";")
        kind = _scalar(fields[0])
        item = fields[1]
        if item.type == "identifier":
            self.bind(item, _Binding(item, kind))
            return
        tokens = parts(item)
        _check(item.type == "init_declarator" and len(tokens) == 3 and tokens[1].type == "=")
        name, _, expr = tokens
        if name.type != "reference_declarator":
            self.bind(name, _Binding(name, kind))
            self.write(name, expr)
            return
        tokens = parts(name)
        _check(len(tokens) == 2 and tokens[0].type == "&" and tokens[0].text == b"&")
        expr = _inner(expr)
        base = self.lookup(expr)
        _check(base.kind == kind, "reference type mismatch")
        self.bind(tokens[1], _Binding(base.slot, kind, (*base.links, tokens[1], expr)))

    def expr(self, node, touched=None, depth=0):
        _limit(depth <= 48)
        if node.type == "identifier":
            binding = self.lookup(node)
            _check(binding.slot in self.values, "uninitialized scalar read")
            if touched is not None:
                touched.add(binding.slot)
            return self.merge(self.values[binding.slot], (("reads", node),),
                              tuple(("aliases", n) for n in binding.links))
        if node.type in {"true", "false", "number_literal"}:
            _limit(node.end_byte - node.start_byte <= 128)
            _check(literal_kind(node))
            return frozenset({("leaves", node)})
        fields = parts(node)
        if node.type == "parenthesized_expression":
            _check(len(fields) == 3 and fields[0].type == "(" and fields[2].type == ")")
            return self.expr(fields[1], touched, depth + 1)
        if node.type == "unary_expression":
            _check(len(fields) == 2 and fields[0].type in {"+", "-", "!", "~"})
            return self.expr(fields[1], touched, depth + 1)
        _check(node.type == "binary_expression" and len(fields) == 3 and fields[1].type in _BINARY,
               "unsupported scalar expression or side effect")
        return self.merge(self.expr(fields[0], touched, depth + 1),
                          self.expr(fields[2], touched, depth + 1))

    def call(self, node, selected):
        fields = parts(node)
        _check(len(fields) == 2 and _name(fields[0]) not in self.names, "expected direct scalar call")
        args = _items(fields[1], "argument_list")
        # Validate even unselected siblings before accepting any input. A copy has
        # its own slot, so visiting its name never exposes its source slots.
        values = {arg: self.expr(arg, self.exposed) for arg in args}
        if selected:
            _check(all(n in values for n in selected), "expected arguments of one call")
            return tuple(_origin(values[n]) for n in selected)
        # A later call could also use references retained by an earlier call.
        for slot in self.exposed:
            self.values[slot] = None

    def run(self, owner, target, selected):
        return self.statements(self.signature(owner), target, selected)

    def statements(self, body, target, selected):
        statements = parts(body)[1:-1]
        _limit(len(statements) <= 128)
        answer = None
        for index, stmt in enumerate(statements):
            fields = parts(stmt)
            if stmt.type == "declaration":
                self.declare(fields)
                continue
            returning = stmt.type == "return_statement"
            if returning:
                _check(index == len(statements) - 1 and fields and fields[0].type == "return")
                fields = fields[1:]
            _check((returning or stmt.type == "expression_statement") and fields and fields[-1].type == ";")
            if len(fields) == 1:
                continue
            _check(len(fields) == 2)
            expr = fields[0]
            if expr.type == "call_expression":
                if expr == target:
                    answer = self.call(expr, selected)
                else:
                    self.call(expr, ())
            elif returning:
                self.expr(expr)
            else:
                tokens = parts(expr)
                _check(expr.type == "assignment_expression" and len(tokens) == 3 and tokens[1].type == "=")
                self.write(tokens[0], tokens[2])
        _check(target is None or answer is not None, "expected a standalone scalar call")
        return answer


def trace(unit, roots, indices=None, *, spend=None) -> tuple[Origin, ...]:
    """Select whole arguments of a single call, optionally by index within roots."""
    return _trace(_State(spend), unit, roots, indices)


def _trace(state, unit, roots, indices=None):
    spend = state.spend
    owner = unit.node
    root = owner.parent
    _check(unit.lang == "cpp" and owner.type == "function_definition" and root
           and root.type == "translation_unit" and not root.has_error)
    _limit(owner.descendant_count <= 4096 and root.end_byte <= 262144)
    if spend is not None:
        spend(1 + owner.descendant_count)
    source = root.text
    _check(not any(t in source for t in (b"#", b"%:", b"??", b"\\")), "possible preprocessing")
    _check(type(roots) is tuple and roots)
    _limit(len(roots) <= 32)
    _check(all(isinstance(n, Node) for n in roots) and len(set(roots)) == len(roots))
    args = roots[0].parent
    _check(args and args.type == "argument_list" and all(n.parent == args for n in roots))
    target = args.parent
    _check(target and target.type == "call_expression")
    if indices is None:
        indices = tuple(range(len(roots)))
    _check(type(indices) is tuple and 0 < len(indices) <= len(roots)
           and all(type(i) is int and 0 <= i < len(roots) for i in indices)
           and len(set(indices)) == len(indices))
    return state.run(owner, target, tuple(roots[i] for i in indices))
