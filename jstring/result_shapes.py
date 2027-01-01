"""Return shapes under a closed, well-typed single-file Java assumption.

Only direct methods on ordinary top-level classes participate. This is a
declaration lookup, not a check of argument conversions or run-time dispatch.
"""

from __future__ import annotations

from tree_sitter import Node

from .bindings import Bindings
from .direct_calls import Unresolved, arguments, parameters
from .model import children
from .symbols import _modifiers


_UNKNOWN = ("unknown", ())
_MAX_CALLS = 256
_TYPES = {"class_declaration", "interface_declaration", "enum_declaration",
          "annotation_type_declaration", "record_declaration"}


def _need(ok):
    if not ok:
        raise Unresolved("unsupported Java result declaration")


def _name(node):
    _need(node and node.type in {"identifier", "type_identifier"}
          and node.end_byte - node.start_byte <= 256)
    value = node.text
    _need(value and b"\\" not in value)
    return value


def _simple(hint):
    _need(hint and hint.type == "type_identifier")
    name = _name(hint)
    _need(name != b"var")
    return name


def _arity(method):
    names = parameters(method, "java")
    for name in names:
        hint = name.parent.child_by_field_name("type")
        _need(hint and hint.type != "generic_type")
    return len(names)


class _Members:
    def __init__(self, owner):
        _need(owner.type == "class_declaration" and not any(
            owner.child_by_field_name(key) for key in ("superclass", "interfaces", "type_parameters")))
        body = owner.child_by_field_name("body")
        _need(body and body.child_count <= 512)
        self.fields = set()
        self.groups = {}
        self.targets = {}
        for member in children(body):
            _need(member.type not in _TYPES)
            if member.type == "field_declaration":
                for decl in member.children_by_field_name("declarator"):
                    self.fields.add(_name(decl.child_by_field_name("name")))
            elif member.type == "method_declaration":
                name = _name(member.child_by_field_name("name"))
                self.groups.setdefault(name, []).append(member)

    def target(self, name, count):
        if name not in self.targets:
            # An unsupported signature can compete even at a different written arity.
            self.targets[name] = {}
            by_count = {}
            for method in self.groups.get(name, ()):
                arity = _arity(method)
                hint = method.child_by_field_name("type")
                _need(hint and hint.type != "generic_type" and not method.child_by_field_name("dimensions"))
                by_count[arity] = None if arity in by_count else method
            self.targets[name] = by_count
        target = self.targets[name].get(count)
        _need(target)
        return target


class _Index:
    def __init__(self, method):
        _need(isinstance(method, Node) and method.type == "method_declaration")
        body = method.parent
        _need(body and body.type == "class_body")
        self.owner = body.parent
        root = self.owner.parent
        _need(root and root.type == "program" and not root.has_error
              and root.descendant_count <= 65536 and root.child_count <= 512
              and root.end_byte - root.start_byte <= 2 * 1024 * 1024)
        _arity(method)
        self.static = "static" in _modifiers(method)
        self.classes = {}
        self.tables = {}
        for decl in children(root):
            if decl.type == "import_declaration":
                _need(not any(c.type == "static" for c in decl.children))
            elif decl.type in _TYPES:
                name = _name(decl.child_by_field_name("name"))
                _need(name not in self.classes and len(self.classes) < 64)
                self.classes[name] = decl
        self.caller = self.members(self.owner)
        self.bindings = Bindings(method, "java", max_nodes=8192)
        _need(not self.bindings.exhausted and "nested declaration omitted" not in self.bindings.issues)

    def members(self, owner):
        _need(owner is not None)
        if owner not in self.tables:
            self.tables[owner] = None
            self.tables[owner] = _Members(owner)
        table = self.tables[owner]
        _need(table is not None)
        return table

    def receiver(self, base):
        if base is None:
            return self.owner, self.static
        if base.type == "this":
            _need(not self.static)
            return self.owner, False
        if base.type == "object_creation_expression":
            hint = base.child_by_field_name("type")
            args = base.child_by_field_name("arguments")
            _need(base.child_count <= 16 and args and children(base) == [hint, args])
            return self.classes.get(_simple(hint)), False
        _need(base.type == "identifier" and not self.bindings.issues)
        name = _name(base)
        _need(name not in self.caller.fields)
        decl = self.bindings.declaration(base)
        if decl is None:
            return self.classes.get(name), True
        _need(name not in self.classes)
        definition = decl.parent
        _need(not definition.child_by_field_name("dimensions"))
        if definition.type == "variable_declarator":
            _need(definition.end_byte <= base.start_byte)
            definition = definition.parent
            _need(definition.type == "local_variable_declaration")
        else:
            _need(definition.type == "formal_parameter")
        hint = definition.child_by_field_name("type")
        return self.classes.get(_simple(hint)), False

    def lookup(self, invocation):
        args = arguments(invocation, "java")
        current = invocation
        for _ in range(96):
            if current == self.bindings.body:
                break
            _need(current and current.type not in _TYPES and current.type not in {
                "lambda_expression", "method_declaration", "class_body", "constructor_declaration",
            })
            current = current.parent
        else:
            raise Unresolved("Java invocation nesting limit")
        base = invocation.child_by_field_name("object")
        ident = invocation.child_by_field_name("name")
        actuals = invocation.child_by_field_name("arguments")
        _need(children(invocation) == ([base] if base else []) + [ident, actuals])
        owner, static_only = self.receiver(base)
        name = _name(ident)
        target = self.members(owner).target(name, len(args))
        mods = _modifiers(target)
        _need(owner == self.owner or "private" not in mods)
        if static_only:
            _need("static" in mods)
        hint = target.child_by_field_name("type")
        return ("void" if hint.type == "void_type" else "value"), (hint,)


class JavaResults:
    """Share a lazy declaration index and bounded answers for one selected method."""

    def __init__(self, method: Node):
        self._method = method
        self._answers = {}
        self._index = None
        self._attempted = False

    def classify(self, invocation: Node) -> tuple[str, tuple[Node, ...]]:
        if not isinstance(invocation, Node) or invocation.type != "method_invocation":
            return _UNKNOWN
        if invocation in self._answers:
            return self._answers[invocation]
        if len(self._answers) >= _MAX_CALLS:
            return _UNKNOWN
        try:
            if not self._attempted:
                self._attempted = True
                self._index = _Index(self._method)
            answer = self._index.lookup(invocation) if self._index else _UNKNOWN
        except Unresolved:
            answer = _UNKNOWN
        self._answers[invocation] = answer
        return answer
