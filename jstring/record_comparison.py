"""Check a selected Java conjunction against an explicit record equality contract.

The only calls admitted are implicit record component accessors. An incomplete
matching with a nonidentity edge is deliberately left unclassified.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath
import re

from tree_sitter import Node

from .predicates import parts
from .structure import position


@dataclass(frozen=True, slots=True, repr=False)
class RecordContract:
    """Require componentwise equality on all non-null pairs of this record.

    Use the full returned expression and the record declaration's name node
    from the supplied source tree. Both conditions must be explicit.
    """

    file: str
    expression: Node
    record: Node
    all_components: bool
    non_null: bool


@dataclass(frozen=True, slots=True)
class _Endpoint:
    parameter: int
    component: int
    primitive: bytes
    selector: Node

    def site(self, file):
        return dict(file=file, component=self.component, **position(self.selector))


_TYPES = {b"byte", b"short", b"int", b"long", b"char", b"boolean"}
_ACCESS = {"public", "private", "protected"}
_RESERVED = frozenset(b"""
abstract assert boolean break byte case catch char class const continue default do
double else enum extends final finally float for goto if implements import
instanceof int interface long native new package private protected public return
short static strictfp super switch synchronized this throw throws transient try
void volatile while true false null _ record sealed permits var yield
""".split())
_FORBIDDEN_COMPONENTS = frozenset(b"clone finalize getClass hashCode notify notifyAll toString wait".split())
_LIMIT = "record comparison budget exceeded"
_MAX_COMPONENTS = 12


class _Unknown(Exception):
    pass


def _require(ok, reason="unsupported Java declaration"):
    if not ok:
        raise _Unknown(reason)


def _name(node):
    _require(node.type == "identifier" and re.fullmatch(rb"[A-Za-z_][A-Za-z0-9_]{0,62}", node.text)
             and node.text not in _RESERVED, "unsupported Java name")
    return node.text


def _shape(items, *expected):
    return tuple(c.type for c in items) == expected


def _declaration(node, allowed):
    items = parts(node)
    flags = set()
    if items and items[0].type == "modifiers":
        for flag in parts(items[0]):
            _require(flag.type in allowed and flag.type not in flags, "unsupported modifier or annotation")
            flags.add(flag.type)
        _require(len(flags & _ACCESS) <= 1, "conflicting access modifiers")
        items = items[1:]
    return flags, items


def _owner(file, node, *, record):
    flags, items = _declaration(node, {"public"} if record else {"public", "final"})
    if record:
        _require(_shape(items, "record", "identifier", "formal_parameters", "class_body"),
                 "expected a simple record")
    else:
        _require(_shape(items, "class", "identifier", "class_body"), "expected a simple helper class")
    key = _name(items[1])
    _require(key not in {b"Object", b"Record", b"java"}, "unsupported type binding")
    if "public" in flags:
        _require(PurePath(file).name == key.decode("ascii") + ".java", "public type filename mismatch")
    return items


def _members(file, root, anchor):
    top = parts(root)
    records = [item for item in top if item.type == "record_declaration"]
    helpers = [item for item in top if item.type == "class_declaration"]
    _require(len(records) == 1 and len(helpers) <= 1 and len(top) == 1 + len(helpers),
             "expected one record with at most one helper class")
    _, name, header, body = _owner(file, records[0], record=True)
    _require(anchor == name, "record declaration outside contract")
    if helpers:
        _require(_shape(parts(body), "{", "}"), "explicit record members")
        _, helper, body = _owner(file, helpers[0], record=False)
        _require(helper.text != name.text, "ambiguous record type")
    members = parts(body)
    _require(_shape(members, "{", "method_declaration", "}"), "expected one comparison method")
    return header, members[1], not helpers


def _components(header):
    entries = parts(header)[1:-1]
    _require(len(entries) <= 2 * _MAX_COMPONENTS - 1, _LIMIT)
    _require(len(entries) >= 3 and len(entries) % 2 and all(c.type == "," for c in entries[1::2]),
             "expected multiple record components")
    components = {}
    for index, item in enumerate(entries[::2], 1):
        decl = parts(item)
        _require(item.type == "formal_parameter" and len(decl) == 2 and decl[0].text in _TYPES,
                 "expected unannotated integral or boolean components")
        key = _name(decl[1])
        _require(key not in _FORBIDDEN_COMPONENTS and key not in components, "invalid or duplicate component")
        components[key] = (index, decl[0].text, decl[1])
    return components


def _parameters(method, owner, node):
    flags, decl = _declaration(method, _ACCESS | {"static", "final"})
    _require("static" in flags and _shape(decl, "boolean_type", "identifier", "formal_parameters", "block"),
             "expected a static boolean method")
    _name(decl[1])
    arguments = parts(decl[2])
    _require(_shape(arguments, "(", "formal_parameter", ",", "formal_parameter", ")"),
             "expected two simple parameters")
    formal = []
    for arg in arguments[1::2]:
        _, fields = _declaration(arg, {"final"})
        _require(_shape(fields, "type_identifier", "identifier") and fields[0].text == owner,
                 "parameters must have the designated record type")
        _name(fields[1])
        formal.append(fields[1])
    _require(formal[0].text != formal[1].text, "duplicate parameter")
    block = parts(decl[3])
    _require(_shape(block, "{", "return_statement", "}"), "expected a single return")
    result = parts(block[1])
    _require(len(result) == 3 and result[1] == node, "select the complete returned expression")
    return formal


def _inner(node, depth):
    while node.type == "parenthesized_expression":
        _require(depth < 64, _LIMIT)
        group = parts(node)
        _require(len(group) == 3, "unsupported parentheses")
        node, depth = group[1], depth + 1
    _require(depth <= 64, _LIMIT)
    return node, depth


def _terms(node):
    # Order comparisons as written. Short circuiting affects which terms are
    # reached, but the allowed primitive operations are pure and total.
    pending = [(node, 0)]
    while pending:
        item, depth = _inner(*pending.pop())
        _require(item.type == "binary_expression", "expected a conjunction of component equalities")
        tokens = parts(item)
        _require(len(tokens) == 3, "unsupported comparison expression")
        left, op, right = tokens
        if op.type in {"&", "&&"}:
            pending.extend(((right, depth + 1), (left, depth + 1)))
        else:
            _require(op.type == "==", "expected primitive equality")
            yield item, left, right, depth + 1


def _endpoint(node, depth, bindings, formal, components, inside):
    value, depth = _inner(node, depth)
    tokens = parts(value)
    if value.type == "method_invocation":
        _require(len(tokens) == 4 and _shape(tokens[1:], ".", "identifier", "argument_list")
                 and _shape(parts(tokens[3]), "(", ")"), "expected an implicit accessor")
    else:
        _require(inside and value.type == "field_access" and len(tokens) == 3
                 and _shape(tokens[1:], ".", "identifier"), "unsupported component access")
    receiver, _ = _inner(tokens[0], depth + 1)
    _require(receiver.type == "identifier", "expected a parameter receiver")
    declaration = bindings.declaration(receiver)
    _require(declaration in formal, "unresolved parameter receiver")
    key = _name(tokens[2])
    _require(key in components, "unresolved component selector")
    index, typ, _ = components[key]
    return _Endpoint(formal.index(declaration), index, typ, tokens[2])


def _check(file, node, unit, components, formal, inside, evidence):
    bindings = unit.bindings
    _require(not bindings.issues, "incomplete parameter bindings")
    seen_first, seen_second, wrong = set(), set(), []
    for k, (term, left, right, depth) in enumerate(_terms(node), 1):
        _require(k <= len(components), "too many comparisons")
        a = _endpoint(left, depth, bindings, formal, components, inside)
        b = _endpoint(right, depth, bindings, formal, components, inside)
        _require(a.parameter != b.parameter and a.primitive == b.primitive,
                 "expected same-type comparisons across the two parameters")
        if a.parameter == 1:
            a, b = b, a
        i, j = a.component, b.component
        _require(i not in seen_first and j not in seen_second, "repeated component endpoint")
        seen_first.add(i)
        seen_second.add(j)
        if i != j:
            wrong.append(k)
        evidence.append(dict(file=file, role="pair", index=k, **position(term), first=a.site(file), second=b.site(file)))
    # Both projections are injective. A full matching is a permutation.
    # A partial matching has an unambiguous omission only on the diagonal.
    missing = [i for i in range(1, len(components) + 1) if i not in seen_first]
    _require(not (wrong and missing), "mixed omissions and noncorresponding pairs")
    status = "missing-components" if missing else "wrong-pairing" if wrong else "all-components"
    return dict(complete=True, kind="record-comparison", status=status, reasons=[],
                assumptions=["all record components required", "non-null record parameters"],
                byteOffset=position(node)["byteOffset"], missing=missing, wrongPairs=wrong, evidence=evidence)


def describe(flow, file: str, node: Node, unit, *, contract: RecordContract | None = None) -> dict:
    """Report a proved matching or abstain. Ordinals start at one."""
    try:
        _require(type(file) is str and len(file) <= 512 and isinstance(node, Node)
                 and type(contract) is RecordContract and type(contract.file) is str and contract.file == file
                 and isinstance(contract.expression, Node) and contract.expression == node
                 and isinstance(contract.record, Node) and contract.all_components is True
                 and contract.non_null is True, "expected a bound all-component non-null equality contract")
        ev = flow.ev
        root = ev.root_of(file)
        _require(root and root.type == "program" and not root.has_error and len(ev._roots) == 1 and not ev._errors
                 and getattr(unit, "lang", None) == ev.language_of(file) == "java", "expected one Java source unit")
        data = ev._data[file]
        _require(len(data) <= 16384 and root.descendant_count <= 4096, _LIMIT)
        _require(not any(x in data for x in (b"\\", b"\0", b"\x1a")) and not re.search(rb"\r(?!\n)", data),
                 "unsupported Java source spelling")
        _require(ev.exact_node(file, *node.byte_range) == node, "selection outside snapshot")
        header, method, inside = _members(file, root, contract.record)
        _require(method == unit.node, "wrong comparison method")
        components = _components(header)
        formal = _parameters(method, contract.record.text, node)
        evidence = [dict(file=file, role="record", **position(contract.record))]
        evidence.extend(dict(file=file, role="component", index=i, **position(name))
                        for i, _, name in components.values())
        evidence.extend(dict(file=file, role="parameter", index=i, **position(name))
                        for i, name in enumerate(formal, 1))
        return _check(file, node, unit, components, formal, inside, evidence)
    except _Unknown as exc:
        return dict(complete=False, kind="unknown", reasons=[str(exc)], assumptions=[], evidence=[])
