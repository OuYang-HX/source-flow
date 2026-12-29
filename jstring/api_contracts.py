"""One declaration-based Java maintenance question at an explicit call site."""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .direct_calls import Unresolved, _require
from .model import children
from .structure import enclosing, position
from .symbols import Owner, _modifiers, _path
from .type_facts import _Inference


@dataclass(frozen=True, slots=True)
class Declaration:
    """A precise method in a supplied file. No textual fallback."""
    file: str
    node: Node


@dataclass(frozen=True, slots=True)
class Prohibition:
    """An exhaustive list of declarations the project has retired."""
    blocked: tuple[Declaration, ...]
    complete: bool = False


@dataclass(frozen=True, slots=True)
class Platform:
    """Each row is a declaration, a classroom release and explicit availability."""
    targets: tuple[int, ...]
    rows: tuple[tuple[Declaration, int, bool], ...]
    complete: bool = False


_MAX_METHODS = 64
_MAX_VERSIONS = 32
_MAX_ROWS = 256
_ANNOTATIONS = {"marker_annotation", "annotation"}
_SIMPLE_ARGUMENTS = {
    "identifier", "true", "false", "string_literal", "character_literal",
    "decimal_integer_literal", "hex_integer_literal", "binary_integer_literal", "octal_integer_literal",
    "decimal_floating_point_literal",
}


def _snapshot(ev, file, node, unit):
    _require(type(file) is str and len(file) <= 1024 and ev.language_of(file) == "java" and unit and unit.lang == "java"
             and isinstance(node, Node) and node.type == "method_invocation"
             and ev.exact_node(file, *node.byte_range) == node and enclosing(node) == unit.node
             and unit.node.type == "method_declaration", "expected a Java method call in this snapshot")
    _require(node.descendant_count <= 128 and node.end_byte - node.start_byte <= 4096
             and unit.node.descendant_count <= 2048, "API call limit exceeded")
    files = ev.files()
    _require(len(files) <= 128, "API snapshot file limit exceeded")
    nodes, size = 0, 0
    for path in files:
        _require(len(path) <= 1024, "API file name limit exceeded")
        if ev.language_of(path) != "java":
            continue
        root = ev.root_of(path)
        _require(root and not root.has_error, "incomplete Java snapshot")
        nodes += root.descendant_count
        size += root.end_byte
        _require(nodes <= 32768 and size <= 1024 * 1024, "API snapshot limit exceeded")


def _owner(index, file, node):
    owner = index.owner(file, node)
    _require(isinstance(owner, Owner) and owner.node.type == "class_declaration"
             and not owner.node.child_by_field_name("type_parameters"), "unproven API class")
    return owner


def _resolve(flow, file, node):
    # Fast direct lookup can succeed for a lone candidate on arity alone.
    # Check applicability and visibility even when no overload competed.
    target = flow.resolver.resolve(file, node)
    _require(target.unit.type == "method_declaration" and target.unit.descendant_count <= 2048
             and len(target.params) <= 16, "API declaration limit exceeded")
    types = flow.resolver.types
    index = types._java_index()
    caller = _owner(index, file, node)
    owner = _owner(index, target.file, target.unit)
    if caller.node != owner.node:
        same_package = caller.qualified_name.rpartition(".")[0] == owner.qualified_name.rpartition(".")[0]
        flags = _modifiers(target.unit)
        _require("private" not in flags and (same_package or
                 "public" in flags and "public" in _modifiers(owner.node)), "inaccessible API method")
    query = _Inference(types)
    for formal, actual in zip(target.params, target.arguments, strict=True):
        decl = formal.parent
        _require(decl.type == "formal_parameter" and not decl.child_by_field_name("dimensions")
                 and query.declared(target.file, decl.child_by_field_name("type")).key == query.expr(file, actual).key,
                 "expected an exact Java method signature")
    return index, caller, owner, target


def _annotations(decl):
    return [item for part in children(decl) if part.type == "modifiers"
            for item in children(part) if item.type in _ANNOTATIONS]


def _deprecated(index, owner, declaration, evidence):
    found = None
    for marker in _annotations(declaration.node):
        name = marker.child_by_field_name("name")
        _require(name and name.type in {"identifier", "scoped_identifier"}
                 and name.end_byte - name.start_byte <= 256, "unproven annotation name")
        spelling = _path(marker)
        if spelling.rpartition(".")[2] != "Deprecated":
            continue
        _require(found is None and spelling in {"Deprecated", "java.lang.Deprecated"}
                 and index._jdk_type(owner, spelling, "Deprecated"), "ambiguous deprecation annotation")
        args = marker.child_by_field_name("arguments")
        seen = set()
        for arg in children(args) if args else ():
            key, value = arg.child_by_field_name("key"), arg.child_by_field_name("value")
            _require(arg.type == "element_value_pair" and key and value and key.text not in seen
                     and ((key.text == b"since" and value.type == "string_literal")
                          or (key.text == b"forRemoval" and value.type in {"true", "false"})),
                     "unproven deprecation arguments")
            seen.add(key.text)
        found = marker
    if found is None:
        return dict(verdict="unmarked")
    evidence.append(dict(file=declaration.file, role="deprecation", **position(found)))
    return dict(verdict="marked")


def _reference(ev, index, value):
    _require(type(value) is Declaration and type(value.file) is str and len(value.file) <= 1024
             and ev.language_of(value.file) == "java"
             and isinstance(value.node, Node) and value.node.type == "method_declaration"
             and ev.exact_node(value.file, *value.node.byte_range) == value.node,
             "invalid or stale API declaration")
    _owner(index, value.file, value.node)
    return value


def _policy(ev, index, declaration, contract, evidence):
    entries = contract.blocked
    _require(contract.complete is True and type(entries) is tuple and len(entries) <= _MAX_METHODS,
             "incomplete or excessive project list")
    blocked = {_reference(ev, index, item) for item in entries}
    _require(len(blocked) == len(entries), "duplicate project entry")
    member = declaration in blocked
    evidence.append(dict(role="prohibition", file=declaration.file, **position(declaration.node),
                         entries=len(entries), listed=member))
    return dict(verdict="prohibited" if member else "not-prohibited")


def _plain_use(node, unit, caller, target):
    """Do not infer absence of a version guard from the nearest branch alone."""
    _require(not _annotations(unit.node) and not _annotations(caller.node),
             "possible annotated availability guard")
    body = unit.node.child_by_field_name("body")
    statements = children(body)
    _require(len(statements) == 1 and statements[0].type in {"return_statement", "expression_statement"},
             "possible guarded API use")
    expr = children(statements[0])
    for _ in range(8):
        if len(expr) != 1 or expr[0].type != "parenthesized_expression":
            break
        expr = children(expr[0])
    receiver = node.child_by_field_name("object")
    _require(expr == [node] and (receiver is None or receiver.type in {"identifier", "this"})
             and all(arg.type in _SIMPLE_ARGUMENTS for arg in target.arguments),
             "possible condition or effect before API use")


def _version(v):
    _require(type(v) is int and 1 <= v <= 2147483647, "invalid platform release")
    return v


def _platform(ev, index, declaration, contract, evidence):
    targets, rows = contract.targets, contract.rows
    _require(contract.complete is True and type(targets) is tuple and 1 <= len(targets) <= _MAX_VERSIONS
             and type(rows) is tuple and 2 <= len(rows) <= _MAX_ROWS, "incomplete or excessive platform table")
    requested = {_version(v) for v in targets}
    _require(len(requested) == len(targets), "duplicate platform target")
    releases, table = set(), {}
    for row in rows:
        _require(type(row) is tuple and len(row) == 3 and type(row[2]) is bool, "invalid availability row")
        decl = _reference(ev, index, row[0])
        version = _version(row[1])
        releases.add(version)
        record = table.setdefault(decl, {})
        _require(len(releases) <= _MAX_VERSIONS and len(table) <= _MAX_METHODS, "platform table limit exceeded")
        _require(version not in record, "duplicate availability entry")
        record[version] = row[2]
    _require(len(releases) >= 2 and requested <= releases and declaration in table
             and all(record.keys() == releases for record in table.values()), "missing availability data")
    versions = sorted(requested)
    record = table[declaration]
    missing = [v for v in versions if not record[v]]
    evidence.append(dict(role="availability", file=declaration.file, **position(declaration.node),
                         versions=[dict(version=v, present=record[v]) for v in versions]))
    return dict(verdict="unavailable" if missing else "available",
                targetVersions=versions, missingVersions=missing)


def describe(flow, file: str, node: Node, unit, *, contract=None) -> dict:
    """Report only the requested declaration fact. No default project or platform policy."""
    question = ("deprecation" if contract is None else "prohibition" if type(contract) is Prohibition
                else "availability" if type(contract) is Platform else "unknown")
    evidence = []
    result = dict(kind="java-api-contract", question=question, evidence=evidence)
    if isinstance(node, Node):
        result.update(position(node))
    try:
        _require(question != "unknown", "unsupported API contract")
        _snapshot(flow.ev, file, node, unit)
        evidence.append(dict(role="call", file=file, **position(node)))
        index, caller, owner, target = _resolve(flow, file, node)
        decl = Declaration(target.file, target.unit)
        result["declaration"] = dict(file=decl.file, **position(decl.node))
        evidence.append(dict(role="declaration", file=decl.file, **position(decl.node)))
        if contract is None:
            answer = _deprecated(index, owner, decl, evidence)
        elif question == "prohibition":
            answer = _policy(flow.ev, index, decl, contract, evidence)
        else:
            _plain_use(node, unit, caller, target)
            answer = _platform(flow.ev, index, decl, contract, evidence)
        return dict(result, complete=True, reasons=[], **answer)
    except Unresolved as exc:
        reason = str(exc)
    except (ValueError, RecursionError, OverflowError):
        reason = "unsupported Java API context"
    return dict(result, complete=False, verdict="unknown", reasons=[reason])
