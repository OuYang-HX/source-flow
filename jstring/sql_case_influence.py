"""Keep PostgreSQL searched CASE arms correlated on one Boolean product."""

from . import boolean_domain, sql_case_plan, text_structure
from .decision_errors import Unsupported
from .structure import position


def _partition(tree, columns, full):
    values = {}

    def visit(part, remaining):
        if not remaining:
            return
        if part[0] == "text":
            values[part[1]] = values.get(part[1], 0) | remaining
            return
        for guard, arm in part[1]:
            # The first TRUE consumes the row. FALSE and NULL both continue.
            matched = remaining & boolean_domain._evaluate(guard, columns, full).yes
            visit(arm, matched)
            remaining ^= matched
            if not remaining:
                return
        visit(part[2], remaining)

    visit(tree, full)
    return values


def _witness(masks, axes, selected):
    radices, strides, columns, _ = axes
    if len(masks) == 1:
        return None
    # Each selected axis can be varied independently. Compare each group
    # with the false row, retaining the other coordinates. Any difference
    # between two groups implies one such differing pair.
    for index in selected:
        for k in range(1, radices[index]):
            shift = strides[index] * k
            changed = 0
            for bits in masks:
                changed |= bits ^ (bits >> shift)
            changed &= columns[index].no
            if changed:
                row = (changed & -changed).bit_length() - 1
                return [row, row+shift]
    return None


def _prepare(flow, file, node, unit, nulls, plans):
    key = file, node, "sql-case", nulls
    if plans is not None and key in plans:
        return plans[key]
    tree, declarations, notes = sql_case_plan.extract(flow, file, node, unit)
    axes = boolean_domain._domain((nulls == "possible",) * len(declarations))
    values = _partition(tree, axes[2], axes[3])
    evidence = [dict(file=file, role="column", index=i, **position(name))
                for i,name in enumerate(declarations)]
    evidence.extend(dict(file=file, role=role, **position(at)) for role,at in notes)
    result = axes, values, evidence, declarations
    if plans is not None:
        if len(plans) >= 4:
            plans.pop(next(iter(plans)))
        plans[key] = result
    return result


def describe(flow, file, node, unit, contract, plans, alignment=None):
    from .input_influence import _finish, _inputs

    if unit.lang != "sql":
        raise Unsupported("a SQL CASE observation requires SQL")
    nulls = contract["nulls"]
    axes, values, evidence, declarations = _prepare(flow, file, node, unit, nulls, plans)
    selected = _inputs(len(axes[0]), contract["mask"])
    assumptions = [
        "PostgreSQL 18 searched CASE, standard UTF-8 text literals, built-in Boolean operations",
        "single-table projection, transform_null_equals off, first TRUE arm in source order",
        "independent Boolean columns by first use, NULL " + nulls + " for each column",
        "exact Unicode text without collation, normalization or receiver conversions",
    ]
    model = contract["model"]
    spec = None
    if model == "sql-text":
        grouped = values
    else:
        if model == "sql-structure":
            spec = {k: v for k, v in contract.items() if k not in ("model", "mask", "nulls", "check")}
            spec["model"] = contract["check"]
            project = text_structure.observer(spec, values)
            assumptions.append("only the supplied literal grammar over complete Unicode text")
        else:
            project = len
            assumptions.append("Unicode code point length")
        grouped = {}
        for text, bits in values.items():
            key = project(text)
            grouped[key] = grouped.get(key, 0) | bits
    if alignment is not None:
        from .review_boolean import _columns
        alignment((grouped, _columns(unit, declarations)))
    change = _witness(grouped.values(), axes, selected)
    data = dict(evidence=evidence, assumptions=assumptions)
    answer = _finish(contract, data, selected, "columns", axes[0], axes[3].bit_length(), change, None)
    answer.update(scope="sql-case", nulls=nulls)
    if spec is not None:
        answer["syntax"] = spec
    return answer
