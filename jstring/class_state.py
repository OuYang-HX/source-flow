"""Direct, lexical Java field accesses in one selected class or member method."""
from __future__ import annotations

import re

from tree_sitter import Node

from .model import children
from .predicates import declared, parts
from .scoped_symbols import ScopedBindings
from .serial_fields import _ACCESS, _Unknown, _identifier, _require
from .structure import position


_LIMIT = "Java class state budget exceeded"
_TARGET = "expected a top-level class or direct method declaration or its name"
_TYPES = {"int", "boolean"}


def _flags(decl, allowed):
    found = [token.type for item in children(decl) if item.type == "modifiers" for token in parts(item)]
    flags = set(found)
    _require(len(flags) == len(found) and flags <= allowed and len(flags & _ACCESS) <= 1
             and not {"final", "volatile"} <= flags, "unsupported or conflicting modifiers")
    return flags


def _storage(name):
    kind = declared(name, "java", storage=True)
    _require(kind in _TYPES, "expected direct int or boolean storage")
    return kind


def _literal(node):
    if node.type in {"true", "false"}:
        return "boolean"
    _require(node.type == "decimal_integer_literal" and re.fullmatch(rb"0|[1-9][0-9]{0,9}", node.text)
             and int(node.text) <= 2_147_483_647, "expected a simple int or boolean literal")
    return "int"


def _name(node):
    name = node.child_by_field_name("name")
    _require(name is not None, "missing declared name")
    _identifier(name)
    return name


def _header(method):
    mods = _flags(method, _ACCESS | {"static", "final"})
    name = _name(method)
    get = method.child_by_field_name
    _require(not (get("type_parameters") or get("dimensions")) and get("body")
             and get("body").type == "block" and not any(c.type == "throws" for c in children(method)),
             "expected a plain direct method body")
    result = "void" if get("type").type == "void_type" else declared(method, "java", result=True, storage=True)
    _require(result in _TYPES | {"void"}, "unsupported method result")
    params, seen = [], set()
    for param in children(get("parameters")):
        _require(param.type == "formal_parameter", "unsupported parameter")
        arg = _name(param)
        _require(arg.text not in seen, "ambiguous parameter declaration")
        seen.add(arg.text)
        params.append((arg, _storage(arg), "final" in _flags(param, {"final"})))
    return name, "static" in mods, result, params


class _Class:
    def __init__(self, decl):
        _flags(decl, {"public", "final"})
        self.name = _name(decl)
        body = decl.child_by_field_name("body")
        _require([c for c in children(decl) if c.type != "modifiers"] == [self.name, body],
                 "unsupported type parameters or inheritance")
        self.fields, self.slots, self.methods = [], {}, {}
        self.remaining = 96
        signatures = set()
        for member in children(body):
            if member.type == "field_declaration":
                flags = _flags(member, _ACCESS | {"static", "volatile", "final", "transient"})
                for var in member.children_by_field_name("declarator"):
                    self._field(var, flags)
            else:
                _require(member.type == "method_declaration", "unsupported class member")
                _require(len(self.methods) < 16, _LIMIT)
                name, static, result, params = _header(member)
                signature = (name.text, tuple(kind for _, kind, _ in params))
                _require(signature not in signatures, "ambiguous method declaration")
                signatures.add(signature)
                self.methods[member] = (name, static, result, params)

    def _field(self, var, flags):
        _require(len(self.fields) < 24, _LIMIT)
        name = _name(var)
        _require(name.text not in self.slots, "ambiguous field declaration")
        kind, value = _storage(name), var.child_by_field_name("value")
        _require(value or "final" not in flags, "blank final field")
        _require(not value or _literal(value) == kind, "inconsistent field initializer")
        self.slots[name.text] = len(self.fields)
        self.fields.append(dict(declaration=position(name), type=kind, static="static" in flags,
                                final="final" in flags, volatile="volatile" in flags,
                                initializer=position(value) if value else None, reads=0, writes=0))

    def charge(self):
        _require(self.remaining > 0, _LIMIT)
        self.remaining -= 1


class _Method:
    """Resolve locals through the existing Java lexical index before considering fields."""

    def __init__(self, owner, method):
        self.owner = owner
        name, static, self.result, params = owner.methods[method]
        self.row = dict(declaration=position(name), static=static, accesses=[], shadowed=[])
        self.bindings = ScopedBindings(method, "java")
        _require(not self.bindings.issues, "unresolved or overlapping local bindings")
        self.locals = {}
        for param, kind, final in params:
            self._declare(param, kind, final, "parameter")
        self._statement(method.child_by_field_name("body"))

    def _declare(self, name, kind, final, origin):
        _require(self.bindings.declaration(name) == name, "unresolved local identity")
        slot = self.owner.slots.get(name.text)
        shadow = None
        if slot is not None:
            shadow = dict(field=slot, origin=origin, declaration=position(name), accesses=[])
            self.row["shadowed"].append(shadow)
        self.locals[name] = kind, final, shadow

    def _access(self, target, mode):
        receiver, name = "simple", target
        if target.type == "field_access":
            obj, name = target.child_by_field_name("object"), target.child_by_field_name("field")
            _require(obj and name and children(target) == [obj, name], "unsupported field access")
            if obj.type == "this":
                _require(not self.row["static"], "this in static context")
                receiver = "this"
            else:
                _require(obj.type == "identifier" and obj.text == self.owner.name.text
                         and obj.text not in self.owner.slots and self.bindings.declaration(obj) is None,
                         "unresolved or obscured class qualifier")
                receiver = "type"
        key = _identifier(name)
        if receiver == "simple" and (decl := self.bindings.declaration(name)):
            # A local is visible even in its own initializer. Never fall back
            # to an outer field when that local has no established value.
            _require(decl in self.locals, "local access before completed declaration")
            kind, final, shadow = self.locals[decl]
            _require(not final or mode == "read", "write to final local or parameter")
            if shadow is not None:
                self.owner.charge()
                shadow["accesses"].append(dict(**position(name), mode=mode))
            return kind
        slot = self.owner.slots.get(key)
        _require(slot is not None, "unresolved field")
        field = self.owner.fields[slot]
        _require(field["static"] or not self.row["static"] and receiver != "type",
                 "missing instance receiver")
        _require(not field["final"] or mode == "read", "write to final field")
        self.owner.charge()
        self.row["accesses"].append(dict(**position(name), receiver=receiver, field=slot, mode=mode))
        field["reads"] += int(mode != "write")
        field["writes"] += int(mode != "read")
        return field["type"]

    def _expr(self, node):
        kind, get = node.type, node.child_by_field_name
        if kind in {"identifier", "field_access"}:
            return self._access(node, "read")
        if kind == "parenthesized_expression":
            return self._expr(children(node)[0])
        if kind == "update_expression":
            _require(self._access(children(node)[0], "read-write") == "int", "expected int update")
            return "int"
        if kind == "unary_expression":
            target = "boolean" if get("operator").type == "!" else "int"
            _require(self._expr(get("operand")) == target, "inconsistent unary operand")
            return target
        if kind == "ternary_expression":
            _require(self._expr(get("condition")) == "boolean", "expected boolean condition")
            yes = self._expr(get("consequence"))
            _require(self._expr(get("alternative")) == yes, "inconsistent conditional branches")
            return yes
        if kind in {"assignment_expression", "binary_expression"}:
            op = get("operator").type
            if kind == "assignment_expression":
                mode = "write" if op == "=" else "read-write"
                left = self._access(get("left"), mode)
                _require(self._expr(get("right")) == left and (left == "int" or op in {"=", "&=", "|=", "^="}),
                         "inconsistent assignment")
                return left
            left = self._expr(get("left"))
            _require(self._expr(get("right")) == left, "inconsistent binary operands")
            if op in {"==", "!="}:
                return "boolean"
            if op in {"|", "&", "^"}:
                return left
            _require(left == ("boolean" if op in {"&&", "||"} else "int"), "unsupported binary operands")
            return "boolean" if op in {"<", "<=", ">", ">="} else left
        return _literal(node)

    def _statement(self, node):
        kind = node.type
        if kind == "block":
            for stmt in children(node):
                self._statement(stmt)
        elif kind == "local_variable_declaration":
            _require(node.parent.type == "block", "expected a block local")
            final = "final" in _flags(node, {"final"})
            for var in node.children_by_field_name("declarator"):
                name, value = _name(var), var.child_by_field_name("value")
                typ = _storage(name)
                _require(value and self._expr(value) == typ, "expected initialized primitive local")
                self._declare(name, typ, final, "local")
        elif kind == "if_statement":
            _require(self._expr(node.child_by_field_name("condition")) == "boolean", "expected boolean test")
            self._statement(node.child_by_field_name("consequence"))
            if other := node.child_by_field_name("alternative"):
                self._statement(other)
        elif kind == "return_statement":
            values = children(node)
            typ = self._expr(values[0]) if values else "void"
            _require(typ == self.result, "inconsistent return")
        elif kind == "expression_statement":
            expr = children(node)[0]
            _require(expr.type in {"assignment_expression", "update_expression"},
                     "unsupported expression statement")
            self._expr(expr)
        else:
            raise _Unknown("unsupported method statement")


def _selection(flow, file, node, unit):
    _require(isinstance(node, Node) and type(file) is str and 0 < len(file) <= 512, _TARGET)
    ev = flow.ev
    root = ev.root_of(file)
    _require(root and root.type == "program" and not root.has_error and len(ev._roots) == 1
             and not ev._errors and ev.language_of(file) == getattr(unit, "lang", None) == "java",
             "expected a single complete Java source unit")
    data = ev._data[file]
    _require(len(data) <= 16_384 and root.descendant_count <= 4096, _LIMIT)
    _require(not any(s in data for s in (b"\\", b"\0", b"\x1a")), "unsupported Java source spelling")
    _require(ev.exact_node(file, *node.byte_range) == node, "selection outside snapshot")
    selected = node.parent if node.type == "identifier" else node
    _require(selected and selected.type in {"class_declaration", "method_declaration"}
             and node in (selected, selected.child_by_field_name("name")), _TARGET)
    method = selected if selected.type == "method_declaration" else None
    _require(getattr(unit, "node", None) == (method or root), "inconsistent selection unit")
    declarations = children(root)
    _require(len(declarations) == 1 and declarations[0].type == "class_declaration",
             "expected one standalone class")
    decl = declarations[0]
    _require((method and method.parent == decl.child_by_field_name("body")) or selected == decl, _TARGET)
    pending = [(root, 0)]
    while pending:
        current, depth = pending.pop()
        _require(depth <= 64, _LIMIT)
        pending.extend((c, depth + 1) for c in children(current))
    return _Class(decl), method


def describe(flow, file: str, node: Node, unit) -> dict:
    """Report explicit field references in source order for the selected scope."""
    site = position(node) if isinstance(node, Node) else dict(line=None, byteOffset=None)
    try:
        owner, method = _selection(flow, file, node, unit)
        methods = [_Method(owner, member).row for member in owner.methods if not method or member == method]
    except _Unknown as exc:
        return dict(kind="class-state", **site, complete=False, reasons=[str(exc)], assumptions=[],
                    status="unknown", scope=None, declaration=None, fields=[], methods=[])
    return dict(kind="class-state", **site, complete=True, reasons=[], status="exact",
                assumptions=["otherwise well-formed standalone Java 21 class",
                             "direct syntactic accesses in selected method bodies only"],
                scope="method" if method else "class", declaration=position(owner.name),
                fields=owner.fields, methods=methods)
