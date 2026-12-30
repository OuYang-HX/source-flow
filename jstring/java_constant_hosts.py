"""Check simple Java type bindings within a complete caller-supplied set.

Assumes valid Java semantics and no competing types outside the supplied
bindings (including implicit imports). Does not search a classpath, resolve
members, or check use-site value shadowing and file names.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from tree_sitter import Node

from .assertion_paths import _ordinary
from .decision_errors import Exhausted
from .guard_values import expect
from .model import children
from .predicates import parts

_SHAPE = "unsupported Java constant host"
_BIND = "unconfirmed Java constant host binding"
_NESTED = {"class_body", "class_declaration", "interface_declaration",
           "record_declaration", "annotation_type_declaration", "enum_declaration"}


@dataclass(frozen=True)
class _Host:
    name: bytes
    package: bytes
    imports: Mapping[bytes, bytes]
    stars: frozenset[bytes]
    public: bool
    extends: bytes | None


def _header(items, owner):
    package = None
    imports = {}
    stars = set()
    for item in items:
        tokens = parts(item)
        expect(len(tokens) in (3, 5) and tokens[1].type in
               {"identifier", "scoped_identifier"}, _SHAPE)
        path = tokens[1].text
        expect(all(s.isascii() and s.decode().isidentifier() for s in path.split(b".")), _SHAPE)
        if item.type == "package_declaration":
            expect(package is None and not imports and not stars and len(tokens) == 3, _SHAPE)
            package = path
            continue
        expect(item.type == "import_declaration", _SHAPE)
        if len(tokens) == 5:
            expect([t.type for t in tokens[2:]] == [".", "asterisk", ";"], _SHAPE)
            stars.add(path)
        else:
            prefix, _, simple = path.rpartition(b".")
            expect(prefix and simple != owner and simple not in imports, _BIND)
            imports[simple] = prefix
    return package or b"", imports, stars


def _host(root, name, role, spend, memo):
    expect(isinstance(root, Node) and root.type == "program" and root.parent is None, _SHAPE)
    if root.end_byte > 65536 or root.descendant_count > 4096:
        raise Exhausted("Java constant host source limit")
    spend(root.descendant_count)
    expect(not root.has_error and root.text and b"\\u" not in root.text, _SHAPE)
    items = children(root)
    expect(items and items[-1].type == "class_declaration", _SHAPE)
    cls = items.pop()
    owner = cls.child_by_field_name("name")
    expect(owner and (role == "consumer" or owner == name), _BIND)
    expect(owner.text.isascii() and owner.text.decode().isidentifier(), _SHAPE)
    # A fresh Node wrapper may denote the same name. Recheck its binding
    # above and require the exact snapshot root even for identical sources.
    if memo is not None:
        for saved, kind, anchor, host in memo:
            if saved is root and kind == role and anchor == owner:
                return host
    package, imports, stars = _header(items, owner.text)
    expected = ["identifier"]
    base = cls.child_by_field_name("superclass")
    extends = None
    if base:
        targets = children(base)
        expect(role != "provider" and len(targets) == 1 and targets[0].type == "type_identifier", _SHAPE)
        extends = targets[0].text
        expected.append("superclass")
    mods = _ordinary(cls, [*expected, "class_body"], {"public", "abstract", "final"})
    expect("abstract" not in mods or "final" not in mods, _SHAPE)
    public = "public" in mods
    if role == "provider":
        expect(public, _SHAPE)
    pending = children(cls.child_by_field_name("body"))
    if role == "parent":
        expect("final" not in mods and all(n.type in {"method_declaration", "constructor_declaration"}
                                           for n in pending), _SHAPE)
    while pending:
        node = pending.pop()
        expect(node.type not in _NESTED and node.type != "type_parameters", _SHAPE)
        pending.extend(children(node))
    host = _Host(owner.text, package, MappingProxyType(imports), frozenset(stars), public, extends)
    if memo is not None and len(memo) < 9:
        memo.append((root, role, owner, host))
    return host


def _visible(source, target):
    if target.package != source.package:
        expect(target.public and target.package, _BIND)
    if target.name in source.imports:
        expect(source.imports[target.name] == target.package, _BIND)
    elif target.package != source.package:
        expect(source.stars == {target.package}, _BIND)


def validate(consumer_root, providers, parents, spend) -> None:
    _validate(consumer_root, providers, parents, spend, None)


def _validate(consumer_root, providers, parents, spend, memo) -> None:
    """Validate consumer-to-provider edges and the nearest-first parent chain."""
    expect(all(isinstance(group, (tuple, list)) for group in (providers, parents)), _SHAPE)
    expect(1 <= len(providers) <= 4 and len(parents) <= 4, _SHAPE)
    consumer = _host(consumer_root, None, "consumer", spend, memo)
    names = {consumer.name}
    child = consumer
    for role, bindings in (("provider", providers), ("parent", parents)):
        for pair in bindings:
            expect(isinstance(pair, (tuple, list)) and len(pair) == 2, _SHAPE)
            root, name = pair
            host = _host(root, name, role, spend, memo)
            expect(host.name not in names, _BIND)
            names.add(host.name)
            if role == "provider":
                _visible(consumer, host)
            else:
                expect(child.extends == host.name, _BIND)
                _visible(child, host)
                child = host
    expect(child.extends is None, _BIND)
