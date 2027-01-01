"""Bounded lexical lookup for simple Java receiver identifiers.

Assume legal Java. This index identifies declarations only. It does not prove
initialization, infer a receiver type, or resolve fields and imports.
"""
from __future__ import annotations

from tree_sitter import Node

from .direct_calls import Unresolved
from .model import children, text


_NODES = 12_000
_DEPTH = 96
_CANDIDATES = 64
_METHODS = {"method_declaration", "constructor_declaration"}
_TYPES = {"class_declaration", "interface_declaration", "record_declaration",
          "annotation_type_declaration", "enum_declaration"}
_BLOCKS = {"block", "constructor_body", "switch_block"}
_NESTED = _METHODS | {"class_body", "lambda_expression", "compact_constructor_declaration"}


def _require(ok, reason="unsupported Java receiver scope"):
    if not ok:
        raise Unresolved(reason)


class JavaScopes:
    """Build once on first lookup and retain only method-local syntax identities."""

    def __init__(self, method: Node):
        self._method = method
        self._ready = None
        self._nested = False
        self._uses = set()
        self._entries = {}
        self._overflow = set()

    def _record(self, name, start, end, *, uncertain=False):
        _require(name and name.type in {"identifier", "type_identifier"})
        key = text(name)
        entries = self._entries.setdefault(key, [])
        if len(entries) >= _CANDIDATES:
            self._overflow.add(key)
            return
        entries.append((start, end, None if uncertain else name))

    def _formal_parameters(self, body):
        params = self._method.child_by_field_name("parameters")
        _require(params)
        for param in children(params):
            if param.type == "receiver_parameter":
                continue
            if param.type == "spread_parameter":
                variables = [v for v in children(param) if v.type == "variable_declarator"]
                _require(len(variables) == 1)
                param = variables[0]
            else:
                _require(param.type == "formal_parameter")
            self._record(param.child_by_field_name("name"), body.start_byte, body.end_byte)
        params = self._method.child_by_field_name("type_parameters")
        if params is not None:
            for param in children(params):
                name = next((v for v in children(param) if v.type == "type_identifier"), None)
                self._record(name, body.start_byte, body.end_byte, uncertain=True)

    def _locals(self, declaration, block):
        parent = declaration.parent
        variables = declaration.children_by_field_name("declarator")
        _require(variables)
        for variable in variables:
            name = variable.child_by_field_name("name")
            _require(name)
            # Scope begins in the declarator's own initializer. A for initializer
            # remains visible through the update and body but not past the loop.
            if parent.type in {"block", "constructor_body", "for_statement"}:
                self._record(name, name.start_byte, parent.end_byte)
            else:
                # In particular, a traditional switch may enter at a later label.
                self._record(name, name.start_byte, block.end_byte, uncertain=True)

    def _resource(self, resource):
        name = resource.child_by_field_name("name")
        if name is None:
            # Java also permits an existing, effectively final resource here.
            _require(resource.child_by_field_name("type") is None)
            return
        spec = resource.parent
        _require(spec.type == "resource_specification")
        body = spec.parent.child_by_field_name("body")
        _require(body and body.type == "block")
        self._record(name, name.start_byte, body.end_byte)

    def _catch(self, param):
        body = param.parent.child_by_field_name("body")
        _require(body and body.type == "block")
        types = [c for c in children(param) if c.type == "catch_type"]
        single = len(types) == 1 and len(children(types[0])) == 1
        self._record(param.child_by_field_name("name"), body.start_byte, body.end_byte,
                     uncertain=not single)

    def _build(self):
        method = self._method
        _require(isinstance(method, Node) and method.type in _METHODS and not method.has_error)
        _require(method.descendant_count <= _NODES and method.end_byte - method.start_byte <= 524288,
                 "Java method scope limit exceeded")
        # An inner routine may capture names outside this method's index.
        parent = method.parent
        for _ in range(_DEPTH):
            if parent is None:
                break
            _require(parent.type not in _METHODS | {"lambda_expression", "block", "constructor_body"})
            parent = parent.parent
        else:
            raise Unresolved("Java enclosing scope limit exceeded")
        body = method.child_by_field_name("body")
        _require(body and body.type in {"block", "constructor_body"})
        self._formal_parameters(body)
        stack = [(body, body, 0)]
        while stack:
            node, block, depth = stack.pop()
            _require(depth <= _DEPTH, "Java scope depth exceeded")
            kind = node.type
            if kind in _NESTED:
                self._nested = True
                continue
            if kind in _TYPES:
                self._nested = True
                self._record(node.child_by_field_name("name"), node.start_byte, block.end_byte,
                             uncertain=True)
                continue
            if kind in _BLOCKS:
                block = node
            elif kind == "identifier":
                self._uses.add(node)
            elif kind == "local_variable_declaration":
                self._locals(node, block)
            elif kind == "enhanced_for_statement":
                loop = node.child_by_field_name("body")
                _require(loop)
                self._record(node.child_by_field_name("name"), loop.start_byte, loop.end_byte)
            elif kind == "catch_formal_parameter":
                self._catch(node)
            elif kind == "resource":
                self._resource(node)
            elif kind == "instanceof_expression":
                name = node.child_by_field_name("name")
                if name:
                    self._record(name, name.start_byte, block.end_byte, uncertain=True)
            elif kind in {"type_pattern", "record_pattern_component", "record_pattern"}:
                # A pattern can outlive the if containing it. Do not infer flow scope.
                for name in children(node):
                    if name.type == "identifier":
                        self._record(name, name.start_byte, block.end_byte, uncertain=True)
            if node.named_child_count:
                stack.extend((child, block, depth + 1) for child in children(node))

    def _ensure(self):
        if self._ready is None:
            self._ready = False
            self._build()
            self._ready = True
        _require(self._ready)

    @property
    def has_nested(self):
        """Other queries may need to rule out captured or local type names."""
        self._ensure()
        return self._nested

    def lookup(self, use: Node) -> Node | None:
        """Return a declaration identifier, or None only for a proven nonlocal name."""
        self._ensure()
        _require(isinstance(use, Node) and use.type == "identifier" and use in self._uses)
        key = text(use)
        _require(key not in self._overflow, "Java name candidate limit exceeded")
        matches = [name for start, end, name in self._entries.get(key, ())
                   if start <= use.start_byte < end]
        if not matches:
            return None
        _require(len(matches) == 1 and matches[0] is not None, "ambiguous Java receiver")
        return matches[0]
