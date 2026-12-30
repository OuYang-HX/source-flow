"""Lexical storage pairs of one ordinary Go assignment.

A pair compares a destination with the corresponding pre-assignment source.
It makes no claim about reachability, stored values or removable writes.
"""
from __future__ import annotations

import re

from tree_sitter import Node

from .bindings import Bindings
from .direct_calls import _require
from .go_scope import package_of
from .model import children
from .predicates import parts
from .structure import enclosing, position


_LIMIT = "assignment pair limit exceeded"


def _one(node):
    values = children(node)
    _require(len(values) == 1, "expected one direct operand")
    return values[0]


def _ungroup(node):
    for _ in range(8):
        if node.type != "parenthesized_expression":
            return node
        node = _one(node)
    raise ValueError(_LIMIT)


def _slot_kind(name):
    parent = name.parent
    if parent.type == "expression_list":
        parent = parent.parent
    return parent.type


class _Names(Bindings):
    """Adapt lexical indexing when grouped writes exceed the scalar binding API.

    Only declarations visible at the assignment are needed. These internal
    references do not describe later reads or reaching definitions.
    """

    def __init__(self, fn, assignment):
        self.at = assignment.start_byte
        super().__init__(fn, "go", max_nodes=2048)

    def _statement(self, node, scope):
        if node.type in {"goto_statement", "labeled_statement"}:
            raise ValueError("unsupported jump scope")
        if node.start_byte >= self.at:
            return
        if node.type in {"assignment_statement", "inc_statement", "dec_statement", "unary_expression"}:
            # Writes and taking an address do not introduce lexical names.
            # Aliasing of elements is checked separately before accepting a base.
            return
        if node.type not in {"var_spec", "const_spec", "short_var_declaration"}:
            return super()._statement(node, scope)
        short = node.type == "short_var_declaration"
        if short:
            names = children(node.child_by_field_name("left"))
            values = node.child_by_field_name("right")
        else:
            names = node.children_by_field_name("name")
            values = node.child_by_field_name("value")
        _require(0 < len(names) <= 32, _LIMIT)
        present = set()
        introduced = False
        for name in names:
            _require(name.type == "identifier", "unsupported declaration pattern")
            key = self._name(name)
            if key == "_":
                continue
            _require(key and key not in present, "ambiguous grouped declaration")
            present.add(key)
            previous = self._symbols.get((scope, key))
            if short and previous is not None:
                _require(_slot_kind(previous.declaration) != "const_spec", "redeclaration of a constant")
                continue
            self._declare(name, scope, node, values)
            introduced = True
        _require(not short or introduced, "short declaration needs a new variable")


def _decimal(node):
    _require(node and node.type == "int_literal" and re.fullmatch(rb"0|[1-9][0-9]{0,5}", node.text),
             "expected a small decimal constant index or length")
    return int(node.text)


def _extent(name, bindings, assignment):
    """Prove a private array, slice literal or fresh pointer to an array literal."""
    source = name.parent
    if source.type == "var_spec":
        _require(source.children_by_field_name("name") == [name], "expected one local array declaration")
        stmt = source.parent
        kind, initial = source.child_by_field_name("type"), source.child_by_field_name("value")
    else:
        stmt = source.parent
        _require(source.type == "expression_list" and stmt.type == "short_var_declaration"
                 and children(source) == [name], "expected a fresh local sequence")
        kind, initial = None, stmt.child_by_field_name("right")
    _require(stmt.parent == assignment.parent and stmt.end_byte <= assignment.start_byte,
             "sequence must originate in the same statement list")
    for declaration, _, reads, writes in bindings.references():
        if declaration == name:
            _require(not any(stmt.end_byte <= use.start_byte < assignment.start_byte for use in (*reads, *writes)),
                     "intervening access to sequence")
            break
    if initial is None:
        _require(kind and kind.type == "array_type", "unknown local array length")
        return _decimal(kind.child_by_field_name("length"))
    _require(not kind, "expected a direct sequence literal")
    literal = _one(initial)
    indirect = literal.type == "unary_expression"
    if indirect:
        items = parts(literal)
        _require(len(items) == 2 and items[0].type == "&", "expected a fresh array address")
        literal = items[1]
    _require(literal.type == "composite_literal", "expected a sequence literal")
    kind = literal.child_by_field_name("type")
    _require(kind.type == "array_type" or (not indirect and kind.type == "slice_type"),
             "expected an array or slice")
    elements = children(literal.child_by_field_name("body"))
    _require(len(elements) <= 64 and all(e.type == "literal_element" and _one(e).type == "int_literal"
                                        for e in elements), "expected an unkeyed list of integer literals")
    if kind.type == "slice_type":
        return len(elements)
    length = _decimal(kind.child_by_field_name("length"))
    _require(len(elements) <= length, "too many array elements")
    return length


def _position(file, node):
    return dict(file=file, **position(node))


def _place(file, expr, bindings):
    atom = _ungroup(expr)
    index = None
    if atom.type == "index_expression":
        index = _decimal(atom.child_by_field_name("index"))
        atom = atom.child_by_field_name("operand")
    _require(atom.type == "identifier" and atom.text != b"_", "expected a direct local variable")
    name = bindings.declaration(atom)
    _require(name and name.end_byte <= atom.start_byte and _slot_kind(name) in {
        "parameter_declaration", "variadic_parameter_declaration", "var_spec", "short_var_declaration",
    }, "unconfirmed local storage")
    location = dict(_position(file, expr), identifier=_position(file, atom),
                    declaration=_position(file, name), element=index)
    return (name, index), location


def _groups(flow, file, node, unit):
    ev = flow.ev
    _require(type(file) is str and len(file) <= 512 and unit and unit.lang == ev.language_of(file) == "go"
             and isinstance(node, Node) and node.type == "assignment_statement"
             and ev.exact_node(file, *node.byte_range) == node, "select one ordinary Go assignment")
    root, fn = ev.root_of(file), unit.node
    _require(len(ev._data[file]) <= 16384 and root.descendant_count <= 4096 and fn.descendant_count <= 2048
             and node.descendant_count <= 256 and node.end_byte - node.start_byte <= 2048, _LIMIT)
    _require(not root.has_error and package_of(children(root)) and fn.parent == root and fn == enclosing(node)
             and fn.type in {"function_declaration", "method_declaration"}
             and node.parent.type in {"statement_list", "block"}, "expected an ordinary local statement")
    left, op, right = parts(node)
    _require(op.type == "=" and left.type == right.type == "expression_list", "expected an ordinary assignment")
    a, b = children(left), children(right)
    _require(1 <= len(a) == len(b) <= 16, "expected one to sixteen matching operand pairs")
    bindings = unit.bindings
    if bindings.issues:
        bindings = _Names(fn, node)
    _require(not bindings.issues, "incomplete lexical scope")
    return a, b, bindings


def describe(flow, file: str, node: Node, unit) -> dict:
    """Pair every write with its source by local declaration and fixed element."""
    try:
        left, right, bindings = _groups(flow, file, node, unit)
        targets = [_place(file, lhs, bindings) for lhs in left]
        sources = [_place(file, rhs, bindings) for rhs in right]
        order = [key for key, _ in targets]
        pairs = []
        for i, ((dest, lhs), (origin, rhs)) in enumerate(zip(targets, sources, strict=True)):
            if dest[1] is not None or origin[1] is not None:
                _require(len(order) == 1 and None not in (dest[1], origin[1]) and dest[0] == origin[0],
                         "expected two elements of one local sequence")
                length = _extent(dest[0], bindings, node)
                _require(max(dest[1], origin[1]) < length, "unconfirmed element bounds")
            pairs.append(dict(index=i, status="same" if dest == origin else "different", left=lhs, right=rhs,
                              earlierWrite=dest in order[:i], laterWrite=dest in order[i + 1:]))
        outcomes = {row["status"] for row in pairs}
        return dict(kind="assignment-pairs", complete=True, status="mixed" if len(outcomes) > 1 else pairs[0]["status"],
                    operator="=", assignment=_position(file, node), pairs=pairs, reasons=[],
                    assumptions=["well-formed Go declarations in the selected source",
                                 "lexical storage identity independent of runtime values"])
    except (ValueError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else _LIMIT
        return dict(kind="assignment-pairs", complete=False, status="unknown", operator=None,
                    assignment=None, pairs=[], reasons=[reason], assumptions=[])
