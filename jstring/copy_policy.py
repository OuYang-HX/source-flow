"""Check caller-specified C++ copy declarations for selected pointer fields.

A requirement concerns the class declarations, never what a function body
does to the field. No ownership, accessibility or move usability is inferred.
"""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from . import copy_members
from .structure import position


_Choice = tuple[str, str]
_ALLOWED = frozenset({
    ("implicit", "defaulted"), ("implicit", "deleted"),
    ("defaulted", "defaulted"), ("defaulted", "deleted"),
    ("handwritten", "handwritten"), ("deleted", "deleted"),
})
_LIMIT = 32


@dataclass(frozen=True, slots=True)
class CopyRequirement:
    """Each allowed alternative is (written form, effective copy status)."""

    member: Node
    constructor: tuple[_Choice, ...]
    assignment: tuple[_Choice, ...]


@dataclass(frozen=True, slots=True)
class CopyPolicy:
    """Only directly selected non-static pointer fields are in scope."""

    file: str
    node: Node
    members: tuple[CopyRequirement, ...]


class _Invalid(Exception):
    pass


def _choices(pairs):
    if (type(pairs) is not tuple or not 1 <= len(pairs) <= len(_ALLOWED)
            or any(type(pair) is not tuple or len(pair) != 2
                   or any(type(word) is not str or len(word) > 16 for word in pair)
                   or pair not in _ALLOWED for pair in pairs)
            or len(set(pairs)) != len(pairs)):
        raise _Invalid("invalid allowed copy declarations")
    return frozenset(pairs)


def _moves(file, node):
    # Only called after copy_members accepted the entire record. Reuse the
    # same signature classifier, including its default-argument and cv rules.
    record = node.parent if node.type == "type_identifier" else node
    owner = record.child_by_field_name("name").text
    rows = []
    for member in record.child_by_field_name("body").named_children:
        if member.is_extra or member.type == "access_specifier":
            continue
        for declaration in member.children_by_field_name("declarator"):
            function, layers = copy_members._unwrap(declaration)
            if function.type != "function_declarator":
                continue
            op = copy_members._special(member, function, layers, owner)
            if op and op[0] in {"move-constructor", "move-assignment"}:
                rows.append(dict(kind=op[0], form=op[1], site=dict(file=file, **position(member))))
    return rows


def _check(ev, file, node, policy, facts):
    if policy is None:
        raise _Invalid("explicit copy policy required")
    if (type(policy) is not CopyPolicy or type(policy.file) is not str or policy.file != file
            or not isinstance(policy.node, Node) or policy.node != node):
        raise _Invalid("policy must select this exact class in this snapshot")
    if type(policy.members) is not tuple or not 1 <= len(policy.members) <= _LIMIT:
        raise _Invalid("expected one to 32 pointer field requirements")
    fields = {(p["byteOffset"]["start"], p["byteOffset"]["end"]) for p in facts["pointers"]}
    seen = set()
    common_ctor = common_assign = _ALLOWED
    ctor, assign = facts["copyConstructor"], facts["copyAssignment"]
    checks = []
    for rule in policy.members:
        if type(rule) is not CopyRequirement or not isinstance(rule.member, Node):
            raise _Invalid("invalid pointer field requirement")
        member = rule.member
        span = member.byte_range
        if (span not in fields or member.type != "field_identifier"
                or ev.exact_node(file, *span) != member):
            raise _Invalid("expected a non-static pointer field of this class in this snapshot")
        if span in seen:
            raise _Invalid("duplicate pointer field requirement")
        seen.add(span)
        constructors, assignments = _choices(rule.constructor), _choices(rule.assignment)
        common_ctor = common_ctor.intersection(constructors)
        common_assign = common_assign.intersection(assignments)
        checks.append(dict(member=dict(file=file, **position(member)),
                           copyConstructor=(ctor["form"], ctor["status"]) in constructors,
                           copyAssignment=(assign["form"], assign["status"]) in assignments))
    # One pair of class-wide declarations must serve all selected fields.
    # A contradictory request gives no judgment on the class.
    if not common_ctor or not common_assign:
        raise _Invalid("conflicting requirements on the same class operation")
    return sorted(checks, key=lambda check: check["member"]["byteOffset"]["start"])


def describe(flow, file: str, node: Node, unit, *, contract: CopyPolicy | None = None) -> dict:
    """Inspect a top-level class specifier or its name in the current snapshot."""
    facts = copy_members.describe(flow, file, node, unit)
    report = dict(kind="copy-policy", complete=False, verdict="unknown", checks=[],
                  declarations=facts, explicitMoves=None, bothCopiesDeleted=None,
                  line=facts["line"], byteOffset=facts["byteOffset"],
                  assumptions=[*facts["assumptions"], "requirements concern source declarations only"])
    if facts["record"] is None:
        return dict(report, reasons=facts["reasons"])
    try:
        report["explicitMoves"] = _moves(file, node)
        if not facts["complete"]:
            return dict(report, reasons=facts["reasons"])
        report["bothCopiesDeleted"] = all(facts[key]["status"] == "deleted"
                                          for key in ("copyConstructor", "copyAssignment"))
        checks = _check(flow.ev, file, node, contract, facts)
    except _Invalid as exc:
        return dict(report, reasons=[str(exc)])
    except (copy_members._Unknown, ValueError, RecursionError):
        return dict(report, reasons=["unsupported copy declaration context"])
    matches = all(c["copyConstructor"] and c["copyAssignment"] for c in checks)
    return dict(report, complete=True, verdict="meets" if matches else "deviates", checks=checks, reasons=[])
