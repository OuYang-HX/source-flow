"""Exact answers about a selected expression over independent primitive inputs."""
from __future__ import annotations

from .boolean_domain import solve
from .contracts import _array, _flag, _require, _shape
from .decision_errors import Exhausted, InvalidInput, Unsupported, is_strict
from .structure import position


def bind(obj):
    """Copy the external JSON schema before looking at a selected expression."""
    _shape(obj, "inputs")
    entries = _array(obj["inputs"], 16)
    _require(entries, "expected at least one Boolean input")
    flags = {}
    for row in entries:
        _shape(row, "name", "nullable")
        key = row["name"]
        _require(type(key) is str and 1 <= len(key) <= 128 and key.isascii() and key.isidentifier()
                 and key not in flags, "expected distinct ASCII input names")
        flags[key] = _flag(row["nullable"])
    return tuple(flags), tuple(flags.values())


def unknown(reason):
    return dict(kind="boolean-outcomes", complete=False, verdict="unknown", counts=None,
                essential=None, witnesses=None, reasons=[reason], evidence=[], assumptions=[])


def describe(flow, file, node, unit, *, contract=None):
    if contract is None:
        if is_strict():
            raise InvalidInput("expected explicit Boolean inputs")
        return unknown("expected explicit Boolean inputs")
    names, nullable = contract
    sql = unit.lang == "sql"
    if sql:
        from .boolean_sql import extract
    else:
        if any(nullable):
            if is_strict():
                raise Unsupported("nullable Boolean inputs require SQL")
            return unknown("nullable Boolean inputs require SQL")
        from .boolean_expression import extract
    try:
        tree, declarations, uses = extract(flow, file, node, unit, names)
        answer = solve(tree, nullable)
    except ValueError as exc:
        if is_strict():
            raise
        return unknown(str(exc))
    except RecursionError:
        if is_strict():
            raise Exhausted("Boolean nesting limit exceeded")
        return unknown("Boolean nesting limit exceeded")

    # Never return the contract names or raw source in a fact. For SQL the
    # declaration is supplied by the caller and only its uses are in the text.
    evidence = []
    if not sql:
        evidence.extend(dict(file=file, role="parameter", index=i, **position(decl))
                        for i, decl in enumerate(declarations))
    evidence.extend(dict(file=file, role="column" if sql else "read", index=i, **position(use))
                    for i, use in uses)
    assumptions = ["independent primitive Boolean inputs in contract order",
                   "last input varies fastest, false then true then NULL when allowed"]
    if sql:
        assumptions.extend(["PostgreSQL built-in Boolean operators, transform_null_equals off",
                            "NULL denotes logical UNKNOWN, only TRUE passes WHERE"])
    else:
        assumptions.extend(["well-formed untransformed source, no external macros or primitive shadowing",
                            "selected expression at function entry, no caller constraints"])
    return dict(kind="boolean-outcomes", complete=True, reasons=[], evidence=evidence,
                assumptions=assumptions, **answer)
