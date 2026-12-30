"""Exact answers about a selected expression over independent primitive inputs."""
from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass

from .boolean_domain import solve
from .contracts import _array, _flag, _require, _shape
from .decision_errors import Exhausted, ExpectedIssue, InvalidInput, Unsupported, is_strict, strict_decisions
from .structure import position


@dataclass(frozen=True, slots=True)
class _Derived:
    order: str
    nulls: str | None = None


def bind(obj):
    """Copy the external JSON schema before looking at a selected expression."""
    if type(obj) is dict and type(obj.get("inputs")) is str:
        order = obj["inputs"]
        if order == "columns":
            _shape(obj, "inputs", "nulls")
            policy = obj["nulls"]
            _require(type(policy) is str and policy in ("possible", "absent"),
                     "expected nulls possible or absent")
            return _Derived(order, policy)
        _shape(obj, "inputs")
        _require(order == "parameters", "expected parameters or columns")
        return _Derived(order)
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


def describe(flow, file, node, unit, *, contract=None, alignment=None):
    if contract is None:
        if is_strict():
            raise InvalidInput("expected explicit Boolean inputs")
        return unknown("expected explicit Boolean inputs")
    sql = unit.lang == "sql"
    derived = isinstance(contract, _Derived)
    if derived:
        if sql != (contract.order == "columns"):
            if is_strict():
                raise Unsupported("Boolean input order incompatible with language")
            return unknown("Boolean input order incompatible with language")
        names, nullable = None, ()
    else:
        names, nullable = contract
    if sql:
        from .boolean_sql import extract
    else:
        if any(nullable):
            if is_strict():
                raise Unsupported("nullable Boolean inputs require SQL")
            return unknown("nullable Boolean inputs require SQL")
        from .boolean_expression import extract
    try:
        # Derived requests distinguish expected abstentions from internal errors
        # even when the caller asks for the legacy unknown result.
        with strict_decisions() if derived else nullcontext():
            tree, declarations, uses = extract(flow, file, node, unit, names)
            if derived:
                nullable = (contract.nulls == "possible",) * len(declarations)
            if alignment is None:
                answer = solve(tree, nullable)
            else:
                from .boolean_domain import _solution
                answer, axes = _solution(tree, nullable)
        if derived:
            answer.update(inputOrder=contract.order, inputCount=len(declarations))
            if sql:
                answer["nulls"] = contract.nulls
    except ValueError as exc:
        if is_strict() or (derived and not isinstance(exc, ExpectedIssue)):
            raise
        return unknown(str(exc))
    except RecursionError:
        if is_strict():
            raise Exhausted("Boolean nesting limit exceeded")
        return unknown("Boolean nesting limit exceeded")

    # SQL has use evidence only. Never return input names or raw source.
    evidence = []
    if not sql:
        evidence.extend(dict(file=file, role="parameter", index=i, **position(decl))
                        for i, decl in enumerate(declarations))
    evidence.extend(dict(file=file, role="column" if sql else "read", index=i, **position(use))
                    for i, use in uses)
    assumptions = ["independent primitive Boolean inputs in contract order",
                   "last input varies fastest, false then true then NULL when allowed"]
    if derived:
        if sql:
            assumptions[0] = "independent Boolean columns assumed in first-read order, no catalog checks"
            assumptions.append("NULL " + contract.nulls + " for every input column")
        else:
            assumptions[0] = "all parameters assumed independent primitive Boolean values in declaration order"
            assumptions.append("untyped parameters require primitive Boolean arguments")
    if sql:
        assumptions.extend(["PostgreSQL built-in Boolean operators, transform_null_equals off",
                            "NULL denotes logical UNKNOWN, only TRUE passes WHERE"])
    else:
        assumptions.extend(["well-formed untransformed source, no external macros or primitive shadowing",
                            "selected expression at function entry, no caller constraints"])
    fact = dict(kind="boolean-outcomes", complete=True, reasons=[], evidence=evidence,
                assumptions=assumptions, **answer)
    if alignment is not None:
        alignment.record(fact, axes, tree, declarations, unit)
    return fact
