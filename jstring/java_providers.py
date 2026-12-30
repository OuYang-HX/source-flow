"""Index a single supplied Java class. No file discovery or Java execution.

The caller validates receiver shadowing, types, bodies and dependency cycles
before evaluating a member. Only names in public may cross the class boundary.
"""
from dataclasses import dataclass

from tree_sitter import Node

from .assertion_paths import _ordinary
from .decision_errors import Exhausted
from .guard_values import expect
from .model import children
from .predicates import parts

_SHAPE = "unsupported Java provider declaration"
_TYPES = {"class_declaration", "interface_declaration", "enum_declaration",
          "annotation_type_declaration", "record_declaration"}


@dataclass(frozen=True)
class Provider:
    owner: bytes
    public: frozenset[bytes]
    declarations: dict[bytes, Node]


def _identifier(node):
    expect(node and node.type == "identifier" and node.text.isascii()
           and node.text.decode().isidentifier(), _SHAPE)
    return node.text


def _unit(root):
    expect(not root.has_error and root.text is not None and b"\\u" not in root.text, _SHAPE)
    package = None
    imports = {}
    items = children(root)
    expect(items and items[-1].type == "class_declaration", _SHAPE)
    cls = items.pop()
    owner = _identifier(cls.child_by_field_name("name"))
    expect(owner != b"String", _SHAPE)
    for item in items:
        tokens = parts(item)
        expect(item.type in {"package_declaration", "import_declaration"}
               and len(tokens) == 3 and tokens[1].type in {"identifier", "scoped_identifier"}, _SHAPE)
        path = tokens[1].text.split(b".")
        expect(all(s.isascii() and s.decode().isidentifier() for s in path), _SHAPE)
        if item.type == "package_declaration":
            expect(package is None and not imports, _SHAPE)
            package = path
        else:
            simple = path[-1]
            expect(len(path) > 1 and simple != owner and simple not in imports
                   and (simple != b"String" or path == [b"java", b"lang", b"String"]), _SHAPE)
            imports[simple] = path
    return cls, owner, package or [], imports


def _member(item):
    kind = item.child_by_field_name("type")
    expect(kind and kind.type in {"integral_type", "boolean_type", "type_identifier"}, _SHAPE)
    field = item.type == "field_declaration"
    expect(field or item.type == "method_declaration", _SHAPE)
    shape = ["variable_declarator"] if field else ["identifier", "formal_parameters", "block"]
    mods = set(_ordinary(item, [kind.type, *shape], {"private", "public", "static", "final"}))
    expect("static" in mods and len(mods & {"private", "public"}) == 1, _SHAPE)
    if field:
        slot = item.child_by_field_name("declarator")
        expect("final" in mods and slot.child_by_field_name("value")
               and len(children(slot)) == 2, _SHAPE)
    else:
        slot = item
        seen = set()
        for param in children(item.child_by_field_name("parameters")):
            typ = param.child_by_field_name("type")
            expect(param.type == "formal_parameter" and typ and
                   typ.type in {"integral_type", "boolean_type", "type_identifier"}, _SHAPE)
            _ordinary(param, [typ.type, "identifier"], {"final"})
            key = _identifier(param.child_by_field_name("name"))
            expect(key not in seen, _SHAPE)
            seen.add(key)
    return _identifier(slot.child_by_field_name("name")), "public" in mods


def build(consumer_root, provider_root, name, spend) -> Provider:
    for root in (consumer_root, provider_root):
        expect(root and root.type == "program" and root.parent is None, _SHAPE)
        if root.end_byte > 65536 or root.descendant_count > 4096:
            raise Exhausted("Java provider source limit")
    spend(provider_root.descendant_count)
    cls, owner, package, _ = _unit(provider_root)
    expect(name == cls.child_by_field_name("name"), _SHAPE)
    mods = _ordinary(cls, ["identifier", "class_body"], {"public", "final"})
    expect("public" in mods, _SHAPE)
    consumer, local, here, imports = _unit(consumer_root)
    expect(owner != local, _SHAPE)
    if owner in imports:
        expect(package and imports[owner] == [*package, owner], _SHAPE)
    else:
        expect(here == package, _SHAPE)
    expect(not consumer.child_by_field_name("type_parameters")
           and all(n.type not in _TYPES for n in children(consumer.child_by_field_name("body"))),
           _SHAPE)
    members = children(cls.child_by_field_name("body"))
    if len(members) > 64:
        raise Exhausted("Java provider declaration limit")
    # Local and anonymous classes can occur inside initializers or methods.
    pending = members.copy()
    while pending:
        node = pending.pop()
        expect(node.type not in _TYPES and node.type != "class_body", _SHAPE)
        pending.extend(children(node))
    declarations = {}
    public = set()
    for item in members:
        key, visible = _member(item)
        expect(key != owner and key not in declarations, _SHAPE)
        declarations[key] = item
        if visible:
            public.add(key)
    return Provider(owner, frozenset(public), declarations)
