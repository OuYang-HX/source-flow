"""Direct Java comparison declarations for an explicitly designated class.

No persistence inference, implementation check or inherited-method lookup.
Only inspect names, signatures and modifiers in the supplied source unit.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath
import re

from tree_sitter import Node

from .structure import position


@dataclass(frozen=True, slots=True, repr=False)
class ComparisonContract:
    """The caller requires this persistent class to declare both methods."""

    file: str
    declaration: Node
    persistent: bool


_METHODS = {b"equals": ((b"Object",), b"boolean"), b"hashCode": ((), b"int")}
_ACCESS = {"public", "private", "protected"}
_LIMIT = "comparison declaration budget exceeded"
_RESERVED = frozenset(b"""
abstract assert boolean break byte case catch char class const continue default do
double else enum extends final finally float for goto if implements import
instanceof int interface long native new package private protected public return
short static strictfp super switch synchronized this throw throws transient try
void volatile while true false null _ record sealed permits var yield
""".split())


class _Unknown(Exception):
    pass


def _require(ok, reason="unsupported Java declaration"):
    if not ok:
        raise _Unknown(reason)


def _name(node):
    _require(node.type == "identifier" and re.fullmatch(rb"[A-Za-z_][A-Za-z0-9_]{0,62}", node.text)
             and node.text not in _RESERVED, "unsupported Java name")
    return node.text


def _flags(node, allowed, *, annotation=False):
    flags, annotated = set(), False
    for item in node.children:
        if annotation and item.type == "marker_annotation":
            _require(not annotated and item.text in {b"@Override", b"@java.lang.Override"},
                     "unsupported method annotation")
            annotated = True
        else:
            _require(item.type in allowed and item.type not in flags, "unsupported modifiers")
            flags.add(item.type)
    _require(len(flags & _ACCESS) <= 1, "conflicting access modifiers")
    return flags, annotated


def _type(node, owner):
    # The compilation unit has a single, non-generic class and no imports.
    kind = node.text
    if kind in {b"java.lang.Object", b"java.lang.String"}:
        return kind.removeprefix(b"java.lang.")
    _require(kind in {owner, b"boolean", b"int", b"String", b"Object"}, "unresolved signature type")
    return kind


def _types(params, owner):
    items = params.children[1:-1]
    _require(len(items) <= 15, _LIMIT)
    _require(not items or len(items) % 2 == 1)
    types, names = [], set()
    for i, item in enumerate(items):
        if i % 2:
            _require(item.type == ",")
            continue
        _require(item.type == "formal_parameter", "unsupported parameter kind")
        parts = item.children
        if parts and parts[0].type == "modifiers":
            _flags(parts[0], {"final"})
            parts = parts[1:]
        _require(len(parts) == 2)
        key = _name(parts[1])
        _require(key not in names, "duplicate parameter name")
        names.add(key)
        types.append(_type(parts[0], owner))
    return tuple(types)


def _method(file, node, owner, signatures):
    parts = node.children
    flags, annotated = set(), False
    if parts[0].type == "modifiers":
        flags, annotated = _flags(parts[0], _ACCESS | {"final", "synchronized", "static"}, annotation=True)
        parts = parts[1:]
    _require(len(parts) == 4 and parts[2].type == "formal_parameters" and parts[3].type == "block",
             "expected a simple method declaration with a body")
    result, name, params, _ = parts
    key, types = _name(name), _types(params, owner)
    _require((key, types) not in signatures, "duplicate method signature")
    signatures.add((key, types))
    if key not in _METHODS:
        _require(not annotated, "unmodeled override")
        if result.type != "void_type":
            _type(result, owner)
        return None
    required, returns = _METHODS[key]
    match = types == required
    if match:
        _require(result.text == returns and "public" in flags and "static" not in flags,
                 "conflicting Object method declaration")
    else:
        _require(not annotated, "override marker on overload")
        _type(result, owner)
    return dict(file=file, role=key.decode("ascii"), matches=match, arity=len(types), **position(name))


def _field(node):
    # Admit simple scalar state without inferring how comparison uses it.
    _require(node.child_count == 4)
    mods, typ, var, semi = node.children
    _require(mods.type == "modifiers" and var.type == "variable_declarator" and semi.type == ";")
    flags, _ = _flags(mods, _ACCESS | {"static", "final"})
    _require("final" in flags and var.child_count == 3 and var.child(1).type == "=")
    init = var.child(2)
    _require((typ.text == b"int" and init.type == "decimal_integer_literal"
              and re.fullmatch(rb"0|[1-9][0-9]{0,8}", init.text))
             or (typ.text == b"boolean" and init.type in {"true", "false"}), "unsupported field")
    return _name(var.child(0))


def _owner(file, root, node):
    classes = [item for item in root.named_children if not item.is_extra]
    _require(len(classes) == 1 and classes[0].type == "class_declaration",
             "expected one class without imports or package declaration")
    parts = classes[0].children
    _require(tuple(c.type for c in parts) == ("modifiers", "class", "identifier", "class_body")
             and parts[2] == node, "select a simple class declaration name")
    flags, _ = _flags(parts[0], {"final", "public"})
    key = _name(node)
    _require("final" in flags and key not in {b"Object", b"String", b"Override", b"java"},
             "unconfirmed class or Object binding")
    if "public" in flags:
        _require(PurePath(file).name == key.decode("ascii") + ".java", "public class filename mismatch")
    return key, parts[3]


def describe(flow, file: str, node: Node, unit, *, contract: ComparisonContract | None = None) -> dict:
    """Report exact method presence at the designated class, never body correctness."""
    try:
        _require(type(file) is str and len(file) <= 512 and isinstance(node, Node) and node.type == "identifier",
                 "expected a class name")
        _require(type(contract) is ComparisonContract and contract.persistent is True
                 and type(contract.file) is str and contract.file == file
                 and isinstance(contract.declaration, Node) and contract.declaration == node,
                 "expected an explicit persistent-class contract for this declaration")
        ev = flow.ev
        root = ev.root_of(file)
        _require(root and root.type == "program" and not root.has_error and getattr(unit, "node", None) == root
                 and unit.lang == ev.language_of(file) == "java" and len(ev._roots) == 1 and not ev._errors,
                 "expected one complete Java source unit")
        data = ev._data[file]
        _require(len(data) <= 16384 and root.descendant_count <= 4096, _LIMIT)
        _require(ev.exact_node(file, *node.byte_range) == node, "selection outside snapshot")
        _require(not any(x in data for x in (b"\\", b"\0", b"\x1a")), "unsupported Java source spelling")
        owner, body = _owner(file, root, node)
        members = [item for item in body.named_children if not item.is_extra]
        _require(len(members) <= 48, _LIMIT)
        evidence = [dict(file=file, role="class", **position(node))]
        fields, signatures, found = set(), set(), set()
        for member in members:
            if member.type == "field_declaration":
                key = _field(member)
                _require(key not in fields, "duplicate field declaration")
                fields.add(key)
                continue
            _require(member.type == "method_declaration", "unsupported member declaration")
            _require(len(signatures) < 32, _LIMIT)
            record = _method(file, member, owner, signatures)
            if record:
                evidence.append(record)
                if record["matches"]:
                    found.add(record["role"])
        missing = [key for key in ("equals", "hashCode") if key not in found]
        return dict(complete=True, reasons=[], kind="declared-comparison-methods",
                    byteOffset=position(node)["byteOffset"],
                    assumptions=["explicit persistent-class contract", "Java 21 direct declarations"],
                    status="missing-declaration" if missing else "both-declared", missing=missing, evidence=evidence)
    except _Unknown as exc:
        return dict(complete=False, reasons=[str(exc)], assumptions=[], kind="unknown", evidence=[])
