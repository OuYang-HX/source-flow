"""On-demand positions in one outer SQL SELECT, without a recursive query summary."""
from __future__ import annotations

from tree_sitter import Node

from .query_shape import _Shape
from .structure import position


_FROM_PARTS = {"relation", "join", "cross_join", "where", "group_by", "having",
               "order_by", "limit", "offset"}
_JOIN_KINDS = {
    (): "inner", ("keyword_inner",): "inner", ("keyword_cross",): "cross",
    ("keyword_left",): "left", ("keyword_left", "keyword_outer"): "left",
    ("keyword_right",): "right", ("keyword_right", "keyword_outer"): "right",
    ("keyword_full",): "full", ("keyword_full", "keyword_outer"): "full",
}


def _require(test, reason="unsupported outer SQL shape"):
    if not test:
        raise ValueError(reason)


def _statement(node: Node) -> Node:
    # For SELECT without FROM the innermost exact node may be the
    # projection. Do not extend a partial selection to capture its FROM.
    if node.type == "select":
        parent = node.parent
        _require(parent and parent.type == "statement" and parent.byte_range == node.byte_range,
                 "expected the entire outer SELECT")
        node = parent
    _require(node.type == "statement" and node.parent and node.parent.type == "program",
             "expected a top-level SQL statement")
    _require(not node.parent.has_error, "SQL parse error")
    return node


def _join(node: Node, parts: list[Node]) -> dict:
    tokens = [part.type for part in parts]
    _require("keyword_join" in tokens, "unsupported SQL join")
    split = tokens.index("keyword_join")
    natural = tokens[0] == "keyword_natural"
    kind = _JOIN_KINDS.get(tuple(tokens[int(natural):split]))
    _require(kind and (kind == "cross") == (node.type == "cross_join")
             and tokens[split+1:split+2] == ["relation"], "unsupported SQL join")
    suffix = tokens[split+2:]
    condition = None
    if natural or kind == "cross":
        _require(not suffix and not (natural and kind == "cross"), "unsupported SQL join condition")
    else:
        _require(len(suffix) == 2 and suffix[0] in {"keyword_on", "keyword_using"},
                 "unsupported SQL join condition")
        condition = suffix[0].removeprefix("keyword_")
    return dict(position(node), kind=kind, natural=natural, condition=condition)


class _Outline(_Shape):
    """Share query_shape's charged child traversal and combined entry cap.

    No nested block is built. A boundary position costs one output entry,
    exactly like a relation or a join. The full recursive shape keeps its
    own block limit and has no dependency on this projection.
    """

    def collect(self, root: Node) -> dict:
        out = dict(relations=[], joins=[], nested=[])
        self._visit(root, "program", 0, out)
        return out

    def _visit(self, node: Node, parent: str, depth: int, out: dict):
        _require(depth <= 64, "SQL syntax depth limit exceeded")
        kind = node.type
        parts = self.children(node) if node.child_count else []
        if kind in {"statement", "subquery"}:
            _require(len(parts) in (1, 2) and parts[0].type == "select"
                     and (len(parts) == 1 or parts[1].type == "from"),
                     "expected a simple SELECT scope")
            if kind == "subquery":
                # Inspect only the scope boundary. No claim is made about
                # the projections or deeper nesting beyond this point.
                self.add(out, "nested", dict(position(node), kind="select"))
                return
            _require(parent == "program", "unsupported SQL scope")
        elif kind == "select":
            _require(parent == "statement" and len(parts) in (2, 3)
                     and parts[0].type == "keyword_select" and parts[-1].type == "select_expression"
                     and (len(parts) == 2 or parts[1].type in {"keyword_all", "keyword_distinct"}))
        elif kind == "from":
            _require(parent == "statement" and len(parts) >= 2 and parts[0].type == "keyword_from"
                     and parts[1].type == "relation"
                     and all(p.type in _FROM_PARTS for p in parts[2:]), "unsupported SQL FROM shape")
        elif kind == "relation":
            _require(parent in {"from", "join", "cross_join"} and parts
                     and parts[0].type in {"object_reference", "subquery"}
                     and [p.type for p in parts[1:]] in ([], ["identifier"], ["keyword_as", "identifier"]),
                     "unsupported SQL relation")
            self.add(out, "relations", dict(position(node), kind=parts[0].type))
        elif kind in {"join", "cross_join"}:
            _require(parent == "from", "unsupported SQL join scope")
            self.add(out, "joins", _join(node, parts))
        elif kind in {"cte", "set_operation", "lateral_join"}:
            raise ValueError("unsupported SQL scope")
        for part in parts:
            self._visit(part, kind, depth+1, out)


def describe(flow, file, node, unit) -> dict:
    """Read the selected syntax tree only. No flow, schema or connection is needed."""
    header = dict(kind="query-outline", scope="outer-select")
    try:
        _require(node is not None and getattr(unit, "lang", None) == "sql", "expected a SQL selection")
        statement = _statement(node)
        _require(unit.node == statement.parent, "unrelated SQL syntax tree")
        rows = _Outline().collect(statement)
    except ValueError as exc:
        return dict(header, complete=False, reasons=[str(exc)], counts=None, relations=[], joins=[], nested=[])
    return dict(header, **position(statement), complete=True, reasons=[],
                counts={name:len(entries) for name,entries in rows.items()}, **rows)
