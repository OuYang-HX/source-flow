"""Query-local pointer copies in straight-line C++ member functions."""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .copy_members import _NAME, _RECORDS, _parts
from .decision_errors import Exhausted, Unsupported
from .model import children
from .structure import position


def _need(ok):
    if not ok:
        raise Unsupported("expected a simple pointer read in a straight-line C++ member")


def _atom(expr):
    for _ in range(16):
        if expr.type != "parenthesized_expression":
            return expr
        parts = children(expr)
        _need(len(parts) == 1)
        expr = parts[0]
    if expr.type == "parenthesized_expression":
        raise Exhausted("receiver parentheses limit exceeded")
    return expr


def _context(node):
    # Bound ascent before enumerating siblings or extracting any source text.
    root = node
    stmt = None
    for _ in range(48):
        parent = root.parent
        if parent is None:
            break
        if parent.type == "compound_statement" and stmt is None:
            stmt = root
        root = parent
    else:
        raise Exhausted("receiver nesting limit exceeded")
    if root.descendant_count > 16384 or root.end_byte > 131072:
        raise Exhausted("receiver translation unit limit exceeded")
    _need(root.type == "translation_unit" and not root.has_error and stmt)
    data = root.text
    _need(not any(token in data for token in (b"#", b"%:", b"??", b"\\", b"\0")))
    body = stmt.parent
    method = body.parent
    _need(method and method.type == "function_definition" and method.child_by_field_name("body") == body)
    members = method.parent
    _need(members and members.type == "field_declaration_list")
    owner = members.parent
    _need(owner.type in _RECORDS and owner.parent == root)
    name = owner.child_by_field_name("name")
    _need(name and name.type == "type_identifier" and _NAME.fullmatch(name.text)
          and _parts(owner)[1:] == [name, members])
    typ = method.child_by_field_name("type")
    decl = method.child_by_field_name("declarator")
    _need(typ and decl and _parts(method) == [typ, decl, body])
    if decl.type == "pointer_declarator":
        decl = decl.child_by_field_name("declarator")
    _need(decl and decl.type == "function_declarator")
    fn = decl.child_by_field_name("declarator")
    _need(fn and fn.type == "field_identifier")
    return root, name.text, stmt


def _read_site(node, stmt):
    expr = node
    while expr.parent.type == "parenthesized_expression":
        expr = expr.parent
    _need(_atom(expr) == _atom(node))
    parent = expr.parent
    if parent.type == "argument_list":
        call = parent.parent
        _need(children(parent) == [expr] and call.type == "call_expression"
              and children(call)[0].type == "identifier")
        expr = call
    elif parent.type == "field_expression":
        parts = _parts(parent)
        _need(len(parts) == 3 and parts[0] == expr and parts[1].type == "->"
              and parts[2].type == "field_identifier")
        expr = parent.parent
        _need(expr.type == "call_expression" and children(expr)[0] == parent)
    elif parent.type == "delete_expression":
        parts = _parts(parent)
        _need(len(parts) == 2 and parts[0].type == "delete" and parts[1] == expr)
        expr = parent
    elif parent.type == "unary_expression":
        _need(children(parent) == [expr])
        expr = parent
    elif parent.type in {"assignment_expression", "init_declarator"}:
        parts = _parts(parent)
        _need(len(parts) == 3 and parts[1].type == "=" and parts[2] == expr)
        if parent.type == "init_declarator":
            _need(stmt.type == "declaration" and parent.parent == stmt
                  and len(children(stmt)) == 2 and parts[0].type in {"identifier", "pointer_declarator"})
            target = parts[0]
            if target.type == "pointer_declarator":
                target = target.child_by_field_name("declarator")
            _need(target and target.type == "identifier" and target.text != _atom(node).text)
            return
        _need(parts[0].type == "identifier")
        expr = parent
    _need(stmt.type in {"expression_statement", "return_statement"} and children(stmt) == [expr])


@dataclass(frozen=True)
class _Value:
    comparison: str
    steps: tuple[tuple[str, Node], ...]

    def copy(self, target):
        return _Value(self.comparison, self.steps + (("write", target),))


class _Frame:
    def __init__(self, root, owner):
        self.root = root
        self.owner = owner
        self.objects = {}
        self.pointers = {}
        self.checked_address = False

    def _address(self, expr):
        parts = _parts(expr)
        _need(len(parts) == 2 and parts[0].type == "&")
        obj = _atom(parts[1])
        _need(obj.type == "identifier" and obj.text in self.objects)
        if not self.checked_address:
            pending = [self.root]
            while pending:
                item = pending.pop()
                _need(item.type != "operator_name")
                pending.extend(item.named_children)
            self.checked_address = True
        return _Value("distinct", (("object", self.objects[obj.text]), ("address", expr)))

    def read(self, expr):
        atom = _atom(expr)
        if atom.type == "this":
            return _Value("same", (("receiver", atom),))
        if atom.text == b"nullptr" and atom.type in {"null", "nullptr"}:
            return _Value("distinct", (("null", atom),))
        if atom.type == "pointer_expression":
            return self._address(atom)
        _need(atom.type == "identifier" and self.pointers.get(atom.text))
        return self.pointers[atom.text]

    def declare(self, stmt):
        parts = children(stmt)
        _need(len(parts) == 2)
        typ, target = parts
        auto = typ.type == "placeholder_type_specifier" and typ.text == b"auto"
        _need(auto or typ.type == "type_identifier" and typ.text == self.owner)
        value = None
        if target.type == "init_declarator":
            value = target.child_by_field_name("value")
            target = target.child_by_field_name("declarator")
            _need(target and value)
        pointer = target.type == "pointer_declarator"
        if pointer:
            _need(len(children(target)) == 1)
            target = target.child_by_field_name("declarator")
        _need(target and target.type == "identifier" and _NAME.fullmatch(target.text))
        key = target.text
        _need(key not in self.objects and key not in self.pointers and key != self.owner)
        if not pointer and not auto:
            _need(value is None or value.type == "initializer_list" and not children(value))
            self.objects[key] = target
        elif value is None:
            _need(not auto)
            self.pointers[key] = None
        else:
            _need(not auto or _atom(value).text != b"nullptr")
            self.pointers[key] = self.read(value).copy(target)

    def step(self, stmt):
        if stmt.type == "declaration":
            self.declare(stmt)
            return
        _need(stmt.type == "expression_statement" and len(children(stmt)) == 1)
        expr = _atom(children(stmt)[0])
        parts = _parts(expr)
        _need(expr.type == "assignment_expression" and len(parts) == 3 and parts[1].type == "=")
        target = _atom(parts[0])
        _need(target.type == "identifier" and target.text in self.pointers)
        self.pointers[target.text] = self.read(parts[2]).copy(target)


def describe(node: Node, lang: str) -> dict:
    _need(lang == "cpp" and node.type in {"this", "identifier", "parenthesized_expression"})
    root, owner, stmt = _context(node)
    _read_site(node, stmt)
    frame = _Frame(root, owner)
    for index, prior in enumerate(children(stmt.parent)):
        if prior == stmt:
            break
        if index >= 128:
            raise Exhausted("receiver statement limit exceeded")
        frame.step(prior)
    value = frame.read(node)
    steps = value.steps + (("selection", node),)
    return dict(kind="receiver-identity", complete=True, reasons=[], comparison=value.comparison,
                assumptions=["well-formed C++17 or later, stable bindings and no macro substitution",
                             "ordinary execution reaching the selection with unchanged object lifetimes",
                             "built-in address-of with no external overloads"],
                evidence=[dict(role=role, **position(site)) for role, site in steps])
