"""Storage identities, point values and declarative row lengths at selected reads."""
from __future__ import annotations

from . import sequence_cells as cells
from .decision_errors import Exhausted, Unsupported
from .structure import position

_TARGET = {
    "java": "array_access", "go": "index_expression", "rust": "index_expression",
    "python": "subscript", "sql": "select",
}
_NATIVE = {"go", "rust", "c", "cpp"}
_TOP = {
    "python": "module", "go": "source_file", "rust": "source_file",
    "java": "class_body", "c": "translation_unit", "cpp": "translation_unit",
}


def _require(test, message="expected an ordinary sequence function"):
    if not test:
        raise Unsupported(message)


def _check_size(root):
    if root.end_byte - root.start_byte > 65_536 or root.descendant_count > 2_048:
        raise Exhausted("sequence unit limit")
    _require(not root.has_error and b"\\" not in root.text and b"??/" not in root.text)


def _query(lang, function, target):
    _require(target.type == _TARGET.get(lang, "subscript_expression"),
             "expected an exact terminal subscript or a SQL select clause")
    if lang == "sql":
        from .sequence_sql import parse
        _check_size(function)
        items = parse(target)
        cells._bounded(items)
        return tuple(cells._number(item) for item in items)

    parent = function.parent
    _require(parent is not None and parent.type == _TOP.get(lang, "program"))
    if lang == "java":
        _require(parent.parent is not None and parent.parent.type == "class_declaration")
    if lang in {"c", "cpp"}:
        _check_size(parent)
        _require(parent.named_children == [function], "expected standalone sequence definition")
    else:
        _check_size(function)
    if lang == "go":
        name = function.child_by_field_name("name")
        _require(name is not None and name.text != b"int", "ambiguous Go element type")
    if lang in _NATIVE:
        from .sequence_native import parse
    else:
        from .sequence_managed import parse
    return cells.run(lang, parse(lang, function, target))


def _assumptions(lang):
    if lang == "sql":
        return ["single literal projection", "one value per selected column"]
    common = ["well-formed program", "ordinary completion of the straight-line prefix",
              "no external mutation"]
    if lang in {"c", "cpp"}:
        common.append("no preprocessor effects")
    elif lang == "go":
        common.append("predeclared int")
    elif lang in {"javascript", "typescript", "tsx", "arkts"}:
        common.append("ordinary dense Number arrays")
    return common


def _coordinates(nodes):
    return tuple((n.start_point.row + 1, n.start_byte, n.end_byte) for n in nodes)


def _positions(coordinates):
    return [{"line": line, "byteOffset": {"start": start, "end": end}}
            for line, start, end in coordinates]


def _layout(values, shape):
    """Check complete records only, including any extra complete records."""
    width, rows, equal = shape
    complete, trailing = divmod(len(values), width)
    extra = len(values) - width * rows
    misses = []
    for row in range(complete):
        offset = row * width
        for left, right in equal:
            if values[offset + left] != values[offset + right]:
                misses.append([row, left, right])
    return dict(width=width, rows=rows, equal=[list(p) for p in equal],
                shortfall=max(0, -extra), surplus=max(0, extra), completeRows=complete,
                trailing=trailing, misses=misses)


def _render(file, lang, node, solution, requirement, spans=None):
    result = dict(kind="sequence-state", complete=True, status="solved", reasons=[],
                  assumptions=_assumptions(lang), comparison="unrequested")
    if lang == "sql":
        values = solution
        _require(not requirement or requirement[0] in {"length-prefix", "row-layout"},
                 "marker changes require mutable storage")
        result.update(storage="projection", final=list(values),
                      projection=dict(file=file, **position(node)))
    else:
        values = solution.final
        allocation = dict(file=file, **position(solution.allocation))
        if spans is None:
            aliases = [position(n) for n in solution.aliases]
            origin = [position(n) for n in solution.origin]
            writes = [position(n) for n in solution.writes]
        else:
            aliases, origin, writes = _positions(spans[0]), _positions(spans[1]), _positions(spans[2])
        result.update(storage=solution.storage, initial=list(solution.initial), final=list(values),
                      index=solution.index, value=solution.value,
                      allocation=allocation,
                      aliasDeclarations=aliases,
                      origin=origin,
                      writes=writes)
    result["length"] = len(values)
    if requirement:
        metric, parameter = requirement
        result["metric"] = metric
        if metric == "length-prefix":
            matches = values[0] == len(values)-1
        elif metric == "row-layout":
            layout = result["layout"] = _layout(values, parameter)
            matches = not (layout["shortfall"] or layout["surplus"] or layout["misses"])
        else:
            before = solution.initial.count(parameter)
            after = values.count(parameter)
            result.update(initialCount=before, finalCount=after)
            matches = {"no-loss": after >= before, "no-gain": after <= before,
                       "preserve": after == before}[metric]
        result["comparison"] = "matches" if matches else "differs"
    return result


def _unknown(status, message):
    return dict(kind="sequence-state", complete=False, status=status,
                reasons=[message], comparison="unknown", assumptions=[])


def describe(flow, file, node, unit, *, contract=None):
    # One point per unit. Only the query is independent of file and contract.
    saved = getattr(unit, "_sequence_state", None)
    lang = unit.lang
    if saved is None or saved[0] != node:
        try:
            solution = _query(lang, unit.node, node)
        except Unsupported as issue:
            # Keep only the deterministic diagnostic, never traceback frames.
            message = str(issue)
            unit._sequence_state = node, None, message
            return _unknown(issue.reason.value, message)
        except Exhausted as issue:
            return _unknown(issue.reason.value, str(issue))
        unit._sequence_state = node, solution, None
        spans = None
    else:
        _, solution, spans = saved
        if solution is None:
            return _unknown(Unsupported.reason.value, spans)
        # Delay coordinate storage until the first repeat. Each rendering
        # still allocates its own lists, positions and byte offsets.
        if spans is None and lang != "sql":
            spans = tuple(_coordinates(group) for group in
                          (solution.aliases, solution.origin, solution.writes))
            unit._sequence_state = node, solution, spans
    try:
        return _render(file, lang, node, solution, contract, spans)
    except (Unsupported, Exhausted) as issue:
        return _unknown(issue.reason.value, str(issue))
