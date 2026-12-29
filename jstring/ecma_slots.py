"""Lexical slots for ECMAScript evaluation graphs with destructuring.

Each slot belongs to a declaration, never a spelling alone. A use nested in
another function may observe a binding at a different time. Retain its name
as an exclusion, without evaluating the nested function.
"""
from __future__ import annotations

from tree_sitter import Node

from .ecma_uses import _Unknown, _require, _one, _signature, _LIMIT, _FUNCTIONS
from .model import children

NAMES = {"identifier", "shorthand_property_identifier", "shorthand_property_identifier_pattern"}
NESTED = _FUNCTIONS | {"generator_function", "generator_function_declaration", "class_declaration", "class"}
_SCOPES = {"statement_block", "for_statement", "for_in_statement", "switch_body", "catch_clause"}
_DEFAULT = {"object_assignment_pattern", "assignment_pattern"}


def _name(n):
    _require(n.type in NAMES and n.end_byte - n.start_byte <= 256 and b"\\" not in n.text,
             "unsupported or escaped identifier")
    return n.text


def _leaves(pattern):
    todo = [pattern]
    while todo:
        p = todo.pop()
        _require(p is not None)
        if p.type in NAMES:
            yield p
        elif p.type in _DEFAULT:
            todo.append(p.child_by_field_name("left"))
        elif p.type == "pair_pattern":
            todo.append(p.child_by_field_name("value"))
        elif p.type in {"array_pattern", "object_pattern"}:
            todo.extend(reversed(children(p)))
        elif p.type == "rest_pattern":
            todo.append(_one(p))
        else:
            raise _Unknown("unsupported declaration pattern")


class Locals:
    """Two passes, first declarations and block ownership, then uses on demand."""

    def __init__(self, root: Node):
        _require(root.descendant_count <= 4096 and root.end_byte-root.start_byte <= 65536, _LIMIT)
        _require(not root.has_error, "incomplete syntax")
        if root.type == "program":
            self.body = root
        elif root.type == "class_static_block":
            self.body = root.child_by_field_name("body")
        else:
            self.body = _signature(root)
        _require(self.body is not None, "missing function body")
        self.module = root.type == "program"
        self.slots, self.kind, self.ready = {}, {}, {}
        self.owners, self.decls = {}, {}
        self.arms = {}
        self.escapes, self.excluded = set(), set()
        self.block, self.parents = {}, {self.body: None}
        self._params(root)
        self._scan()

    def _params(self, root):
        for field in ("parameter", "parameters"):
            params = root.child_by_field_name(field)
            if params is None:
                continue
            for p in ([params] if field == "parameter" else children(params)):
                item = p.child_by_field_name("pattern") or p
                self._declare(item, self.body, "parameter", 0)

    def _declare(self, pattern, scope, kind, ready):
        for name in _leaves(pattern):
            token = _name(name)
            _require(token not in {b"arguments", b"eval", b"undefined"}, "special local identifier")
            if kind == "var":
                enclosing = scope
                while enclosing is not None:
                    shadow = self.owners.get((enclosing, token))
                    _require(shadow is None or self.kind[shadow] != "catch",
                             "var declaration conflicts with catch parameter")
                    enclosing = self.parents[enclosing]
                scope = self.body
            key = scope, token
            decl = self.owners.get(key)
            if decl is None:
                _require(len(self.slots) < 128, _LIMIT)
                self.slots[name] = len(self.slots)
                self.kind[name] = kind
                self.owners[key] = decl = name
                self.ready[name] = ready if kind in {"let", "const"} else 0
                if self.module and kind == "var":
                    self.excluded.add(name)
            else:
                _require(kind == "var" and self.kind[decl] in {"parameter", "var"},
                         "ambiguous local declaration")
            self.decls[name] = decl

    def _capture(self, node):
        todo = [node]
        while todo:
            current = todo.pop()
            if current.type in NAMES:
                name = _name(current)
                _require(name not in {b"eval", b"arguments"}, "possible dynamic or aliased access")
                self.escapes.add(name)
            todo.extend(children(current))

    def _scan(self):
        todo = [(self.body, self.body, 0)]
        while todo:
            node, scope, depth = todo.pop()
            _require(depth <= 96, _LIMIT)
            kind = node.type
            get = node.child_by_field_name
            if kind in NESTED:
                self._capture(node)
                continue
            if kind in NAMES:
                _require(_name(node) not in {b"eval", b"arguments"}, "dynamic or aliased local access")
            if kind in {"export_statement", "import_statement"}:
                self._capture(node)
                continue
            if kind in {"with_statement", "await_expression", "yield_expression", "using_declaration",
                        "internal_module", "enum_declaration", "ambient_declaration"}:
                raise _Unknown("unsupported lexical environment or suspension")
            if kind in {"type_annotation", "type_arguments", "type_alias_declaration", "interface_declaration"}:
                continue
            if node != self.body and kind in _SCOPES:
                self.parents[node], scope = scope, node
            self.block[node] = scope
            if kind in {"switch_case", "switch_default"}:
                self.arms[node] = node
            elif node.parent in self.arms:
                self.arms[node] = self.arms[node.parent]
            if kind == "variable_declarator":
                parent = node.parent
                token = parent.child_by_field_name("kind")
                form = token.type if token else "var"
                _require(parent.type in {"variable_declaration", "lexical_declaration"}
                         and form in {"var", "const", "let"})
                self._declare(get("name"), scope, form, node.end_byte)
            elif kind == "for_in_statement" and get("kind"):
                form = get("kind").type
                _require(form in {"var", "const", "let"} and not get("value"))
                self._declare(get("left"), scope, form, get("right").end_byte)
            elif kind == "catch_clause" and get("parameter"):
                _require(get("parameter").type == "identifier", "unsupported catch parameter")
                self._declare(get("parameter"), scope, "catch", 0)
            todo.extend((n, scope, depth + 1) for n in reversed(children(node)))

    def resolve(self, node, *, write=False):
        if node in self.decls:
            return self.decls[node]
        scope = self.block.get(node)
        token = _name(node)
        while scope is not None:
            decl = self.owners.get((scope, token))
            if decl is not None:
                _require(node.start_byte >= self.ready[decl], "access before lexical initialization")
                if scope.type == "switch_body" and self.kind[decl] in {"let", "const"}:
                    _require(self.arms.get(node) == self.arms.get(decl),
                             "case dispatch may skip lexical initialization")
                _require(not write or self.kind[decl] != "const", "write to immutable local")
                return decl
            scope = self.parents[scope]
        return None

    def eligible(self, decl):
        _require(decl is not None and decl not in self.excluded and _name(decl) not in self.escapes,
                 "external, exported or captured destination")
