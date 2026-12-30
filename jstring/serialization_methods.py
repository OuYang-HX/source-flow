"""Position-only serialization method shapes for one ordinary final Java class."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from tree_sitter import Node

from .predicates import parts
from .serial_fields import _ACCESS, _Unknown, _identifier, _require
from .structure import position


_OBJECT = b"java.lang.Object"
_MARKER = b"java.io.Serializable"
_ANNOTATION = b"java.io.Serial"
_IO = b"java.io.IOException"
_STREAM = b"java.io.ObjectStreamException"
_MISSING = b"java.lang.ClassNotFoundException"
_JAVA_LANG = {_OBJECT, _MISSING, b"java.lang.String"}
_KNOWN = _JAVA_LANG | {_MARKER, _ANNOTATION, _IO, _STREAM, b"java.io.ObjectInputStream",
                      b"java.io.ObjectOutputStream", b"java.io.ObjectInput", b"java.io.ObjectOutput",
                      b"java.io.InputStream", b"java.io.OutputStream"}
_RESERVED = {item.rsplit(b".", 1)[1] for item in _KNOWN} | {b"java"}
_INHERITED = frozenset(b"clone equals finalize getClass hashCode notify notifyAll toString wait".split())
_NUMERIC = frozenset(b"byte short int long float double char".split())
_LIMIT = "serialization declaration budget exceeded"
_TYPE = "unconfirmed Java type identity"
_MEMBER = "unsupported method declaration"
_SCOPE = "expected a single top-level final class with a direct standard marker"


@dataclass(frozen=True, slots=True)
class _Role:
    label: str
    result: bytes
    parameters: tuple[bytes, ...]
    exceptions: tuple[bytes, ...]
    fallback: str = "absent"


_ROLES = {
    b"writeObject": _Role("write-fields", b"void", (b"java.io.ObjectOutputStream",), (_IO,), "default"),
    b"readObject": _Role("read-fields", b"void", (b"java.io.ObjectInputStream",), (_IO, _MISSING), "default"),
    b"readObjectNoData": _Role("read-without-data", b"void", (), (_STREAM,)),
    b"writeReplace": _Role("write-substitute", _OBJECT, (), (_STREAM,)),
    b"readResolve": _Role("read-substitute", _OBJECT, (), (_STREAM,)),
}


def _kinds(nodes):
    return [item.type for item in nodes]


def _qualified(node):
    """Join ordinary name components only, preserving lexical boundaries."""
    suffix = []
    while node.type in {"scoped_identifier", "scoped_type_identifier"}:
        nodes = parts(node)
        _require(len(suffix) < 2 and len(nodes) == 3 and nodes[1].type == "."
                 and nodes[2].type in {"identifier", "type_identifier"}, _TYPE)
        suffix.append(nodes[2].text)
        node = nodes[0]
    _require(node.type in {"identifier", "type_identifier"}, _TYPE)
    return b".".join([node.text, *reversed(suffix)])


def _imports(nodes):
    _require(len(nodes) <= 16, _LIMIT)
    available = {item.rsplit(b".", 1)[1]: item for item in _JAVA_LANG}
    for entry in nodes:
        fields = parts(entry)
        _require(entry.type == "import_declaration" and _kinds(fields) == ["import", "scoped_identifier", ";"],
                 "expected ordinary single-type imports")
        full = _qualified(fields[1])
        _require(full in _KNOWN, _TYPE)
        short = full.rsplit(b".", 1)[1]
        _require(short not in available or available[short] == full, _TYPE)
        available[short] = full
    return available


def _resolve(node, available):
    name = _qualified(node)
    if name in _KNOWN:
        return name
    _require(name in available, _TYPE)
    return available[name]


def _type(node, available):
    array = node.type == "array_type"
    if array:
        fields = parts(node)
        _require(len(fields) == 2 and fields[1].type == "dimensions" and _kinds(parts(fields[1])) == ["[", "]"], _TYPE)
        node = fields[0]
    if node.type in {"void_type", "integral_type", "boolean_type", "floating_point_type"}:
        token = node.text
        _require(token in _NUMERIC or token in {b"void", b"boolean"}, _TYPE)
    else:
        token = _resolve(node, available)
    _require(not array or token != b"void", _TYPE)
    return token + (b"[]" if array else b"")


def _entries(tokens, limit):
    _require(len(tokens) <= limit * 2 - 1, _LIMIT)
    _require(not tokens or len(tokens) % 2 == 1 and all(t.type == "," for t in tokens[1::2]), _MEMBER)
    return tokens[::2]


def _parameters(node, available):
    tokens = parts(node)
    _require(len(tokens) >= 2 and tokens[0].type == "(" and tokens[-1].type == ")", _MEMBER)
    entries = _entries(tokens[1:-1], 8)
    signature, names = [], set()
    for i, param in enumerate(entries):
        fields = parts(param)
        if fields and fields[0].type == "modifiers":
            _require(_kinds(parts(fields.pop(0))) == ["final"], _MEMBER)
        _require(len(fields) in (2, 3), _MEMBER)
        token = _type(fields[0], available)
        _require(token != b"void", _TYPE)
        if param.type == "spread_parameter":
            _require(i == len(entries) - 1 and _kinds(fields[1:]) == ["...", "variable_declarator"]
                     and _kinds(parts(fields[2])) == ["identifier"], _MEMBER)
            name = parts(fields[2])[0]
            token += b"[]"
        else:
            _require(param.type == "formal_parameter" and fields[1].type == "identifier", _MEMBER)
            name = fields[1]
            if len(fields) == 3:
                _require(fields[2].type == "dimensions" and _kinds(parts(fields[2])) == ["[", "]"], _MEMBER)
                token += b"[]"
        key = _identifier(name)
        _require(key not in names, "duplicate parameter declaration")
        names.add(key)
        signature.append(token)
    return tuple(signature)


def _modifiers(nodes, available):
    flags, annotation = set(), None
    for node in nodes:
        if node.type in {"annotation", "marker_annotation"}:
            fields = parts(node)
            _require(annotation is None and len(fields) in (2, 3) and fields[0].type == "@"
                     and _resolve(fields[1], available) == _ANNOTATION, "unconfirmed method annotation")
            if len(fields) == 3:
                _require(fields[2].type == "annotation_argument_list" and _kinds(parts(fields[2])) == ["(", ")"],
                         "unsupported annotation arguments")
            annotation = position(node)
        else:
            _require(node.type in _ACCESS | {"static", "final"} and node.type not in flags, _MEMBER)
            flags.add(node.type)
    _require(len(flags & _ACCESS) <= 1, _MEMBER)
    return flags, annotation


def _body(node, result, flags, owner):
    fields = parts(node)
    _require(node.type == "block" and fields and fields[0].type == "{" and fields[-1].type == "}", _MEMBER)
    if result == b"void":
        _require(len(fields) == 2, "expected an empty method body")
        return
    _require(len(fields) == 3 and fields[1].type == "return_statement", _MEMBER)
    statement = parts(fields[1])
    _require(len(statement) == 3 and statement[0].type == "return" and statement[-1].type == ";", _MEMBER)
    value = statement[1]
    if result in _NUMERIC:
        valid = value.type == "decimal_integer_literal" and value.text == b"0"
    elif result == b"boolean":
        valid = value.type in {"true", "false"}
    else:
        valid = value.type == "null_literal" or (value.type == "this" and "static" not in flags
                                                 and result in {_OBJECT, owner, _MARKER})
    _require(valid, "expected an inert return compatible with the result type")


def _ordinary_fields(node, available, names):
    """Admit fields that cannot declare or redirect a serialization hook."""
    error = "unsupported field declaration"
    tokens = parts(node)
    flags = set()
    if tokens and tokens[0].type == "modifiers":
        mods = _kinds(parts(tokens.pop(0)))
        flags = set(mods)
        _require(len(flags) == len(mods) and len(flags & _ACCESS) <= 1
                 and flags <= _ACCESS | {"static", "transient", "volatile", "final"}
                 and not {"volatile", "final"} <= flags, error)
    _require(len(tokens) >= 3 and tokens[-1].type == ";", error)
    kind = _type(tokens[0], available)
    _require(kind != b"void", error)
    for decl in _entries(tokens[1:-1], 16):
        cols = parts(decl)
        _require(decl.type == "variable_declarator" and len(cols) in {1, 3}, error)
        name = _identifier(cols[0])
        _require(name not in names and name != b"serialPersistentFields", error)
        _require(len(names) < 64, _LIMIT)
        names[name] = position(cols[0])
        if len(cols) == 1:
            _require("final" not in flags, error)
            continue
        _require(cols[1].type == "=", error)
        value = cols[2]
        if kind == b"boolean":
            _require(value.type in {"true", "false"}, error)
        elif kind in _NUMERIC:
            # No evaluation of expressions or references to other declarations.
            _require(value.type == "decimal_integer_literal" and len(value.text) <= 20, error)
            digits = value.text
            long = digits.endswith((b"l", b"L"))
            if long:
                _require(kind in {b"long", b"float", b"double"}, error)
                digits = digits[:-1]
            _require(digits.isdigit(), error)
            bits = {b"char": 16, b"short": 15, b"byte": 7}.get(kind, 63 if long else 31)
            _require(int(digits) < 1 << bits, error)
        else:
            _require(value.type == "null_literal", error)


def _method(node, owner, available):
    _require(node.type == "method_declaration", _MEMBER)
    fields = parts(node)
    mods = parts(fields.pop(0)) if fields and fields[0].type == "modifiers" else []
    flags, annotation = _modifiers(mods, available)
    _require(len(fields) in (4, 5) and _kinds(fields[1:3]) == ["identifier", "formal_parameters"], _MEMBER)
    result, name = _type(fields[0], available), _identifier(fields[1])
    _require(name != owner and name not in _INHERITED, _MEMBER)
    signature = _parameters(fields[2], available)
    role = _ROLES.get(name)
    _require(annotation is None or role, "annotation on an unmodeled method")
    if len(fields) == 5:
        _require(fields[3].type == "throws", _MEMBER)
        tokens = parts(fields[3])
        _require(len(tokens) > 1 and tokens[0].type == "throws", _MEMBER)
        exceptions = [_resolve(n, available) for n in _entries(tokens[1:], 2)]
        allowed = role.exceptions if role else (_IO, _STREAM, _MISSING)
        _require(len(exceptions) == len(set(exceptions)) and set(exceptions).issubset(allowed),
                 "unsupported declared exception types")
    _body(fields[-1], result, flags, owner)
    evidence = dict(site=position(fields[1]), method=position(node), annotation=annotation)
    mismatches = []
    if role:
        if "static" in flags:
            mismatches.append("static")
        if role.result == b"void" and "private" not in flags:
            mismatches.append("access")
        if result != role.result:
            mismatches.append("result")
        if signature != role.parameters:
            mismatches.append("parameters")
    return name, signature, evidence, mismatches


def _class(file, root, selected):
    nodes = parts(root)
    _require(nodes and nodes[-1].type == "class_declaration", _SCOPE)
    cls = nodes.pop()
    available = _imports(nodes)
    fields = parts(cls)
    _require(_kinds(fields) == ["modifiers", "class", "identifier", "super_interfaces", "class_body"], _SCOPE)
    flags = _kinds(parts(fields[0]))
    _require(flags in (["final"], ["public", "final"], ["final", "public"]), _SCOPE)
    name = fields[2]
    _require(selected in (cls, name), "select the class or its declared name")
    owner = _identifier(name)
    _require(owner not in _RESERVED and owner not in _ROLES, _TYPE)
    if "public" in flags:
        _require(PurePath(file).name == owner.decode("ascii") + ".java", "public class filename mismatch")
    interface = parts(fields[3])
    _require(_kinds(interface) == ["implements", "type_list"], _SCOPE)
    markers = parts(interface[1])
    _require(len(markers) == 1 and _resolve(markers[0], available) == _MARKER, _SCOPE)
    available[owner] = owner
    members = parts(fields[4])
    _require(members and members[0].type == "{" and members[-1].type == "}", _SCOPE)
    _require(len(members) <= 34, _LIMIT)
    rows = {key: dict(role=role.label, status=role.fallback, matched=None, nonmatching=[])
            for key, role in _ROLES.items()}
    seen, ordinary = set(), {}
    for entry in members[1:-1]:
        if entry.type == "field_declaration":
            _ordinary_fields(entry, available, ordinary)
            continue
        key, signature, evidence, mismatches = _method(entry, owner, available)
        # Static, visibility, return and throws cannot distinguish Java overloads.
        _require((key, signature) not in seen, "conflicting method signatures")
        seen.add((key, signature))
        if key in rows:
            if mismatches:
                rows[key]["nonmatching"].append(dict(evidence, mismatches=mismatches))
            else:
                rows[key].update(status="declared", matched=evidence)
    return position(name), position(markers[0]), list(rows.values()), list(ordinary.values())


def describe(flow, file: str, node: Node, unit) -> dict:
    """Classify written serialization method declarations, without runtime claims."""
    location = position(node) if isinstance(node, Node) else dict(line=None, byteOffset=None)
    try:
        _require(type(file) is str and 0 < len(file) <= 512 and isinstance(node, Node)
                 and node.type in {"class_declaration", "identifier"}, _SCOPE)
        ev = flow.ev
        root = ev.root_of(file)
        _require(root and root.type == "program" and not root.has_error and getattr(unit, "node", None) == root
                 and ev.language_of(file) == unit.lang == "java" and len(ev._roots) == 1 and not ev._errors,
                 "expected a single complete Java source unit")
        data = ev._data[file]
        _require(len(data) <= 16384 and root.descendant_count <= 4096, _LIMIT)
        _require(ev.exact_node(file, *node.byte_range) == node, "class selection outside snapshot")
        _require(not any(t in data for t in (b"\\", b"\0", b"\x1a")), "unsupported Java source spelling")
        declaration, marker, rows, ordinary = _class(file, root, node)
    except _Unknown as exc:
        return dict(kind="serialization-methods", **location, complete=False, reasons=[str(exc)], assumptions=[],
                    status="unknown", declaration=None, marker=None, rows=[])
    explicit = any(r["matched"] for r in rows)
    return dict(kind="serialization-methods", **location, complete=True, reasons=[],
                assumptions=["standalone Java 21 class with standard library types",
                             "declaration matching only, no runtime or method-body claims"],
                status="explicit" if explicit else "default", declaration=declaration, marker=marker, rows=rows,
                **({"ordinaryFields": ordinary} if ordinary else {}))
