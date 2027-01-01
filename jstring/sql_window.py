"""Projection-local operands of ordinary PostgreSQL aggregates and inline windows."""
from .sql_columns import _ref
from .sql_projection import _items, _kinds, _need, _parts

_SCOPE = "expected an ordinary aggregate or explicit inline window"
AGGREGATES = {b"min", b"max", b"sum", b"avg", b"count"}


def _filter(node):
    parts = _parts(node)
    _need(_kinds(parts) == ("keyword_filter", "(", "where", ")"), _SCOPE)
    where = _parts(parts[2])
    _need(len(where) == 2 and where[0].type == "keyword_where", _SCOPE)
    return where[1]


def arguments(parts):
    _need(len(parts) >= 3 and parts[1].type == "(", _SCOPE)
    name = _ref(parts[0])
    filters = ()
    if parts[-1].type == "filter_expression":
        _need(name in AGGREGATES, _SCOPE)
        filters = (_filter(parts[-1]),)
        parts = parts[:-1]
    _need(parts[-1].type == ")", _SCOPE)
    raw = parts[2:-1]
    if not raw:
        _need(name not in AGGREGATES, _SCOPE)
        return ()
    distinct = raw[0].type == "keyword_distinct"
    if distinct:
        _need(name in AGGREGATES, _SCOPE)
        raw = raw[1:]
    args = tuple(_parts(t) for t in _items(raw, "term"))
    _need(all(len(arg) == 1 for arg in args), _SCOPE)
    if len(args) == 1 and args[0][0].type == "all_fields":
        # COUNT(*) depends on rows, but mentions no individual column.
        _need(name == b"count" and not distinct and _kinds(_parts(args[0][0])) == ("*",), _SCOPE)
        return (args[0][0],) + filters
    return tuple(arg[0] for arg in args) + filters


def _frame(node):
    parts = _parts(node)
    _need(parts and parts[0].type in ("keyword_rows", "keyword_range", "keyword_groups"), _SCOPE)
    _need(_kinds(parts[1:]) in (("frame_definition",), ("keyword_between", "frame_definition",
                                                       "keyword_and", "frame_definition")), _SCOPE)
    for definition in parts[1:]:
        if definition.type != "frame_definition":
            continue
        pair = _parts(definition)
        if _kinds(pair) == ("keyword_current", "keyword_row"):
            continue
        _need(len(pair) == 2 and pair[1].type in ("keyword_preceding", "keyword_following")
              and (pair[0].type == "keyword_unbounded" or
                   pair[0].type == "literal" and pair[0].text.isdigit()), _SCOPE)


def _order(node):
    parts = _parts(node)
    _need(_kinds(parts[:2]) == ("keyword_order", "keyword_by"), _SCOPE)
    for item in _items(parts[2:], "order_target"):
        row = _parts(item)
        _need(row, _SCOPE)
        tail = row[1:]
        if tail and tail[0].type == "direction":
            _need(_kinds(_parts(tail[0])) in (("keyword_asc",), ("keyword_desc",)), _SCOPE)
            tail = tail[1:]
        _need(_kinds(tail) in ((), ("keyword_nulls", "keyword_first"), ("keyword_nulls", "keyword_last")), _SCOPE)
        yield row[0]


def operands(parts):
    _need(_kinds(parts) == ("invocation", "keyword_over", "window_specification"), _SCOPE)
    frame = _parts(parts[2])
    _need(len(frame) >= 2 and frame[0].type == "(" and frame[-1].type == ")", _SCOPE)
    refs = [parts[0]]
    tail = frame[1:-1]
    if tail and tail[0].type == "partition_by":
        cols = _parts(tail[0])
        _need(_kinds(cols[:2]) == ("keyword_partition", "keyword_by"), _SCOPE)
        refs.extend(_items(cols[2:]))
        tail = tail[1:]
    if tail and tail[0].type == "order_by":
        refs.extend(_order(tail[0]))
        tail = tail[1:]
    if tail and tail[0].type == "window_frame":
        _frame(tail[0])
        tail = tail[1:]
    _need(not tail, _SCOPE)
    return refs
