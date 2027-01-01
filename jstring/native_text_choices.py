"""Adapt ordinary C, C++ and Rust argument values to finite observations."""

from .decision_errors import Exhausted, Unsupported
from .native_text_plan import plan
from .native_text_values import evaluate
from .structure import position
from .text_choices import _row_ids, unknown


def _partition(formals, values):
    size = 1 << len(formals)
    labels = [None] * size
    groups = sorted(list(_row_ids(mask)) for mask in values.values())
    for index, group in enumerate(groups):
        for row in group:
            if row >= size or labels[row] is not None:
                raise Unsupported("overlapping text choices")
            labels[row] = index
    if None in labels:
        raise Unsupported("incomplete text choices")
    axes = []
    for index, name in enumerate(formals):
        step = 1 << index
        changes = any(labels[r] != labels[r | step] for r in range(size) if not r & step)
        axes.append(dict(**position(name), changesReach=False, changesValue=changes))
    return dict(groups=groups, inputs=size, parameters=axes, excluded=[],
                comparison="fixed" if len(groups) == 1 else "varies")


def describe(flow, file, node, unit, observe, *, common_literals=False):
    data = unknown()
    data["scope"] = "composed-text"
    data["assumptions"].append("ordinary UTF-8 text literals and built-in choices, no macros or encoding changes")
    data["assumptions"].append("the final direct call accepts the selected text without conversion")
    try:
        formals, bindings = plan(flow.ev.root_of(file), unit.node, node, unit.lang)
        values, notes, steps = evaluate(unit.lang, formals, bindings, node, common_literals=common_literals)
        result = _partition(formals, values)
    except (Unsupported, Exhausted) as exc:
        data.update(status=exc.reason.value, reasons=[str(exc)])
        return data
    evidence = [dict(file=file, role="selected read", **position(node))]
    evidence.extend(dict(file=file, role=role, **position(at)) for role, at in notes)
    data.update(complete=True, status="solved", steps=steps, evidence=evidence, **result)
    observe.record(data, values)
    return data
