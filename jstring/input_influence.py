"""Paired finite worlds: vary a group of inputs while fixing every other coordinate.

A change of reachability is distinct from different observations on two
arriving rows. Neither establishes input provenance outside the declared box.
"""
from __future__ import annotations

from . import boolean_domain, boolean_outcomes, text_shape, text_structure
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .structure import SyntaxIndexExhausted
from .structure import position
from .text_choices import _row_ids

CASE_MODELS = ("sql-text", "sql-length", "sql-structure")
MODELS = ("text", "length", "symbol", "boolean", "sql-boolean", "structure", "returns", "arguments", *CASE_MODELS)


def unknown(reason):
    return dict(kind="input-influence", complete=False, comparison="unknown", status="unsupported",
                reasons=[reason], evidence=[], assumptions=[], changeWitness=None, reachWitness=None)


def _inputs(size, mask):
    if mask >= 1 << size:
        raise Unsupported("selected input is outside this declaration")
    return [i for i in range(size) if mask & (1 << i)]


def _finish(contract, base, selected, order, radices, reached, change, reach):
    total = 1
    for r in radices:
        total *= r
    verdict = ("unreachable" if not reached else "changes" if change
               else "reach-only" if reach else "stable")
    return dict(kind="input-influence", model=contract["model"], complete=True,
                comparison=verdict, status="solved", reasons=[], selected=selected, inputOrder=order,
                radices=list(radices), rows=total, reached=reached, witnessOrder="last-fastest",
                changesValue=bool(change), changesReach=bool(reach),
                changeWitness=change, reachWitness=reach, evidence=base["evidence"],
                assumptions=[*base["assumptions"], "vary the selected input group, hold every other input fixed",
                             "the group is supplied by the caller, no runtime provenance inferred"])


def _text_pair(first, second, size):
    # Text paths use the low bit for the first formal. Public witness rows
    # here use the same order as the Boolean domain, last input fastest.
    def reverse(value):
        return sum(((value >> i) & 1) << (size - 1 - i) for i in range(size))
    return [reverse(first), reverse(second)]


def _compare(values, size, mask):
    # Compare with the first reaching representative for each fixed context.
    # Adjacent single-bit flips alone miss correlated survivors after exits.
    groups, excluded = {}, {}
    change = reach = None
    reached = 0
    for row, observation in enumerate(values):
        fixed = row & ~mask
        if observation is None:
            excluded.setdefault(fixed, row)
        else:
            reached += 1
            first, previous = groups.setdefault(fixed, (row, observation))
            if change is None and observation != previous:
                change = _text_pair(first, row, size)
        if reach is None and fixed in groups and fixed in excluded:
            reach = _text_pair(groups[fixed][0], excluded[fixed], size)
    return reached, change, reach


def _text(flow, file, node, unit, contract, plans, local_helpers, transforms, alignment=None):
    data, partition = text_shape.partition(flow, file, node, unit, plans, local_helpers, transforms)
    if not data["complete"]:
        result = unknown(data["reasons"][0])
        result.update(status=data["status"], reasons=data["reasons"])
        return result
    size = len(data["parameters"])
    selected = _inputs(size, contract["mask"])
    values = [None] * data["inputs"]
    parse = None
    if contract["model"] == "structure":
        spec = {k: v for k, v in contract.items() if k not in ("model", "mask", "check")}
        spec["model"] = contract["check"]
        parse = text_structure.observer(spec, partition.values)
    observed = {} if alignment is not None else None
    for group, (text, bits) in enumerate(partition.values.items()):
        if parse:
            value = parse(text)
        elif contract["model"] == "length":
            value = len(text)
        elif contract["model"] == "symbol":
            value = text_shape.count(text, contract["symbol"], contract["region"]) >= contract["minimum"]
        else:
            value = group
        if observed is not None:
            # Group indices have meaning only within this version. Preserve
            # exact equality across revisions until the alignment is sealed.
            key = text if contract["model"] == "text" else value
            observed[key] = observed.get(key, 0) | bits
        for row in _row_ids(bits):
            values[row] = value
    if observed is not None:
        alignment((observed, None))
    result = _finish(contract, data, selected, "parameters", (2,) * size,
                     *_compare(values, size, contract["mask"]))
    result["evidence"] = [*result["evidence"], *(
        dict(file=file, role="parameter", index=i, line=p["line"], byteOffset=p["byteOffset"])
        for i, p in enumerate(data["parameters"]))]
    if parse:
        result["syntax"] = spec
        result["assumptions"].append("only the supplied literal grammar over complete Unicode text")
    if contract["model"] == "length":
        result["assumptions"].append("Unicode code point length, without normalization")
    if contract["model"] == "symbol":
        result.update({k: contract[k] for k in ("region", "symbol", "minimum")})
        result["assumptions"].append("symbol occurrences counted before receiver interpretation")
    return result


class _Rows:
    def record(self, fact, axes, tree, declarations, unit):
        self.radices, self.strides, self.table, self.size = axes

    def witness(self, position):
        # The complete Cartesian product connects any two points by single
        # coordinate changes. One pivot suffices even for three-valued SQL.
        for i, (step, column) in enumerate(boolean_domain._axes(self.radices, self.size)):
            if i != position:
                continue
            for k in range(1, self.radices[i]):
                shift = k * step
                for bits in (self.table.yes, self.table.no):
                    difference = column.no & (bits ^ (bits >> shift))
                    if difference:
                        row = (difference & -difference).bit_length() - 1
                        return [row, row + shift]
        raise RuntimeError("missing essential-input witness")


def _boolean(flow, file, node, unit, contract, plans):
    order = "columns" if contract["model"] == "sql-boolean" else "parameters"
    schema = boolean_outcomes._Derived(order, contract.get("nulls"))
    key = file, node, schema
    saved = plans.pop(key, None) if plans is not None else None
    if saved is None:
        rows = _Rows()
        fact = boolean_outcomes.describe(flow, file, node, unit, contract=schema, alignment=rows)
    else:
        fact, rows = saved
    if plans is not None:
        if len(plans) >= 4:
            plans.pop(next(iter(plans)))
        plans[key] = fact, rows
    selected = _inputs(len(rows.radices), contract["mask"])
    pivot = next((i for i in selected if i in fact["essential"]), None)
    change = rows.witness(pivot) if pivot is not None else None
    return _finish(contract, fact, selected, order, rows.radices, rows.size, change, None)


def describe(flow, file, node, unit, *, contract, _plans=None, local_helpers=False, transforms=False,
             alignment=None):
    try:
        if contract["model"] == "returns":
            from .return_influence import describe as returns
            answer = returns(flow, file, node, unit, contract)
        elif contract["model"] in CASE_MODELS:
            from .sql_case_influence import describe as projected
            answer = projected(flow, file, node, unit, contract, _plans, alignment)
        elif contract["model"] in ("boolean", "sql-boolean"):
            answer = _boolean(flow, file, node, unit, contract, _plans)
        else:
            answer = _text(flow, file, node, unit, contract, _plans, local_helpers, transforms, alignment)
        if answer["complete"]:
            answer["point"] = dict(file=file, **position(node))
        return answer
    except (IndexLimit, SyntaxIndexExhausted, Exhausted, RecursionError) as exc:
        return dict(unknown(str(exc) or "input analysis nesting limit exceeded"), status="exhausted")
    except (Unresolved, Unsupported) as exc:
        return unknown(str(exc) or "unsupported finite input question")
