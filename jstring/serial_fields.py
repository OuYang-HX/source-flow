"""A closed Java type graph for default serial fields of ordinary final classes.

Only declarations and initializers in one supplied source unit are inspected.
No class loading, execution, object streams, or database state are involved.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath
import re

from tree_sitter import Node

from .structure import position


_ACCESS = {"public", "protected", "private"}
_LIMIT = "Java declaration graph budget exceeded"
_RESERVED = frozenset(b"""
abstract assert boolean break byte case catch char class const continue default do
double else enum extends final finally float for goto if implements import
instanceof int interface long native new package private protected public return
short static strictfp super switch synchronized this throw throws transient try
void volatile while true false null _ record sealed permits var yield
""".split())


@dataclass(frozen=True)
class _Field:
    name: Node
    storage: str
    kind: str
    target: bytes | None = None


@dataclass(frozen=True)
class _Class:
    name: Node
    marked: bool
    fields: tuple[_Field, ...]


class _Unknown(Exception):
    pass


def _require(ok, reason="unsupported Java class structure"):
    if not ok:
        raise _Unknown(reason)


def _shape(node):
    return tuple(item.type for item in node.children)


def _identifier(name):
    _require(name.type == "identifier" and re.fullmatch(rb"[A-Za-z_][A-Za-z0-9_]{0,62}", name.text)
             and name.text not in _RESERVED, "unsupported Java identifier")
    return name.text


def _field(node):
    _require(node.type == "field_declaration" and node.child_count == 4,
             "expected only single initialized fields")
    mods, typ, var, semi = node.children
    _require(mods.type == "modifiers" and var.type == "variable_declarator" and semi.type == ";")
    flags = set(_shape(mods))
    _require("final" in flags and flags <= _ACCESS | {"static", "transient", "final"}
             and len(flags) == mods.child_count and len(flags & _ACCESS) <= 1,
             "expected simple final fields")
    storage = "static" if "static" in flags else "transient" if "transient" in flags else "default"
    _require(var.child_count == 3 and _shape(var)[:2] == ("identifier", "="), "expected direct initializer")
    name, _, expr = var.children
    _require(_identifier(name) != b"serialPersistentFields", "custom field list not modeled")
    if typ.type == "boolean_type" and expr.type in {"true", "false"}:
        return _Field(name, storage, "primitive")
    if typ.type == "integral_type" and typ.text == b"int":
        _require(expr.type == "decimal_integer_literal" and re.fullmatch(rb"0|[1-9][0-9]{0,8}", expr.text),
                 "expected small decimal initializer")
        return _Field(name, storage, "primitive")
    if typ.text in {b"String", b"java.lang.String"}:
        _require(expr.type == "string_literal" and _shape(expr) in {
            ('"', '"'), ('"', "string_fragment", '"')
        }, "expected simple string initializer")
        return _Field(name, storage, "string")
    _require(typ.type == "type_identifier" and expr.type == "object_creation_expression"
             and _shape(expr) == ("new", "type_identifier", "argument_list")
             and expr.child(1).text == typ.text and _shape(expr.child(2)) == ("(", ")"),
             "unconfirmed member type or initializer")
    return _Field(name, storage, "object", typ.text)


def _class(file, node, imported):
    _require(node.type == "class_declaration" and _shape(node) in {
        ("modifiers", "class", "identifier", "class_body"),
        ("modifiers", "class", "identifier", "super_interfaces", "class_body"),
    }, "expected a top-level final class without explicit superclass")
    mods, _, name, *interfaces, body = node.children
    key = _identifier(name)
    _require(key not in {b"java", b"String", b"Serializable", b"Object"}, "ambiguous Java type identity")
    _require(_shape(mods) in {("final",), ("public", "final"), ("final", "public")})
    if "public" in _shape(mods):
        _require(PurePath(file).name == key.decode("ascii") + ".java", "public class filename mismatch")
    if interfaces:
        clause, = interfaces
        _require(_shape(clause) == ("implements", "type_list"))
        marker = clause.child(1).text
        _require(marker == b"java.io.Serializable" or (imported and marker == b"Serializable"),
                 "unconfirmed marker interface")
    items = [item for item in body.named_children if not item.is_extra]
    _require(len(items) <= 16, _LIMIT)
    fields = tuple(_field(item) for item in items)
    _require(len({f.name.text for f in fields}) == len(fields), "duplicate field declaration")
    return key, _Class(name, bool(interfaces), fields)


def _types(file, root, selected):
    nodes = [n for n in root.named_children if not n.is_extra]
    imported = bool(nodes and nodes[0].type == "import_declaration")
    if imported:
        item = nodes.pop(0)
        _require(_shape(item) == ("import", "scoped_identifier", ";")
                 and item.child(1).text == b"java.io.Serializable", "unsupported Java imports")
    _require(len(nodes) <= 32, _LIMIT)
    result, count, chosen = {}, 0, None
    for item in nodes:
        key, cls = _class(file, item, imported)
        _require(key not in result, "duplicate class declaration")
        result[key] = cls
        count += len(cls.fields)
        _require(count <= 128, _LIMIT)
        if cls.name == selected and cls.marked:
            chosen = key
    _require(chosen is not None, "select a marked class declaration name")
    return result, chosen


def _check_construction(classes):
    """Reject cycles even through ignored fields. At most 32 distinct levels."""
    active, done = set(), set()

    def check(key):
        _require(key in classes, "unresolved member class")
        _require(key not in active, "cyclic construction outside model")
        if key in done:
            return
        active.add(key)
        for field in classes[key].fields:
            if field.target is not None:
                check(field.target)
        active.remove(key)
        done.add(key)

    for key in classes:
        check(key)


def _proof(file, classes, selected):
    # Stop at a non-marked member and never follow static or transient edges.
    pending, reached = [selected], set()
    while pending:
        key = pending.pop()
        if key in reached:
            continue
        reached.add(key)
        cls = classes[key]
        if cls.marked:
            pending.extend(f.target for f in cls.fields if f.storage == "default" and f.target is not None)
    evidence, status = [], "supported-members"
    for key, cls in classes.items():
        if key not in reached:
            continue
        evidence.append(dict(file=file, **position(cls.name), role="class", serializable=cls.marked))
        if not cls.marked:
            status = "nonserializable-member"
            continue
        for field in cls.fields:
            spot = dict(file=file, **position(field.name), role="field", storage=field.storage, valueKind=field.kind)
            if field.target is not None:
                spot["target"] = dict(file=file, **position(classes[field.target].name))
            evidence.append(spot)
    return status, evidence


def describe(flow, file: str, node: Node, unit) -> dict:
    """Explain the default member closure at an exact top-level class name."""
    try:
        ev = flow.ev
        _require(type(file) is str and len(file) <= 512 and isinstance(node, Node)
                 and node.type == "identifier", "expected a Java class name")
        root = ev.root_of(file)
        _require(root and root.type == "program" and not root.has_error and getattr(unit, "node", None) == root
                 and unit.lang == ev.language_of(file) == "java" and len(ev._roots) == 1 and not ev._errors,
                 "expected a single complete Java source unit")
        data = ev._data[file]
        _require(len(data) <= 16384 and root.descendant_count <= 4096, _LIMIT)
        _require(ev.exact_node(file, *node.byte_range) == node, "class selection outside snapshot")
        _require(not any(x in data for x in (b"\\", b"\0", b"\x1a")), "unsupported Java source spelling")
        classes, chosen = _types(file, root, node)
        _check_construction(classes)
        status, evidence = _proof(file, classes, chosen)
        return dict(complete=True, kind="default-serial-fields", reasons=[], status=status,
                    assumptions=["closed Java 21 source unit", "ordinary construction", "default serial fields"],
                    byteOffset=position(node)["byteOffset"], evidence=evidence)
    except _Unknown as exc:
        return dict(complete=False, reasons=[str(exc)], assumptions=[], kind="unknown", evidence=[])
