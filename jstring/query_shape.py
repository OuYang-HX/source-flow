"""Bounded SQL syntax summaries. Only simple identifier nodes expose source text."""
from __future__ import annotations

from tree_sitter import Node

from .structure import position

_BLOCKS = {"statement", "subquery"}
_OPERATIONS = {"select", "update", "insert", "delete", "set_operation"}


def _name(out: dict, key: str, node: Node | None):
    if node and node.type == "identifier" and node.end_byte - node.start_byte <= 64:
        name = node.text.decode("utf-8")
        if name.isidentifier():
            out[key] = name


def _entry(node: Node, value: Node) -> dict:
    result = dict(position(node), kind=value.type)
    _name(result, "alias", node.child_by_field_name("alias"))
    if value.type in {"field", "object_reference"}:
        _name(result, "name", value.child_by_field_name("name"))
        _name(result, "schema", value.child_by_field_name("schema"))
    first = value.named_child(0) if value.named_child_count else None
    if first and first.type == "object_reference":
        key = "name" if value.type == "invocation" else "qualifier"
        _name(result, key, first.child_by_field_name("name"))
    return result


class _Shape:
    def __init__(self):
        self.nodes = 4096
        self.blocks = 32
        self.entries = 128
        self.reasons = set()

    def children(self, node: Node) -> list[Node]:
        self.nodes -= node.child_count
        if self.nodes < 0:
            raise ValueError("SQL syntax node limit exceeded")
        return [n for n in node.named_children if not n.is_extra]

    def block(self, node: Node, kind: str) -> dict:
        self.blocks -= 1
        if self.blocks < 0:
            raise ValueError("SQL query block limit exceeded")
        return dict(position(node), kind=kind, projections=[], relations=[], joins=[],
                    groupBy=[], orderBy=[], distinct=False, where=False, having=False,
                    limit=False, offset=False, nested=[])

    def add(self, out: dict, key: str, entry: dict):
        self.entries -= 1
        if self.entries < 0:
            raise ValueError("SQL summary entry limit exceeded")
        out[key].append(entry)

    def query(self, node: Node, depth: int) -> dict:
        children = self.children(node)
        kind = next((n.type for n in children if n.type != "cte"
                     and not n.type.startswith("keyword_")), "unknown")
        out = self.block(node, kind)
        if kind not in _OPERATIONS:
            self.reasons.add("unsupported SQL statement")
            return out
        if node.parent and node.parent.type == "cte":
            _name(out, "cte", node.parent.named_child(0))
        for child in children:
            self.walk(child, out, depth + 1)
        return out

    def walk(self, node: Node, out: dict, depth: int):
        if depth > 64:
            raise ValueError("SQL syntax depth limit exceeded")
        typ = node.type
        if typ in _BLOCKS:
            out["nested"].append(self.query(node, depth))
            return
        parts = self.children(node)
        if typ == "set_operation":
            # Keep each SELECT's projections and relations separate.
            out["operations"], out["branches"] = [], []
            branch = None
            for child in parts:
                if child.type.startswith("keyword_"):
                    out["operations"].append(child.type.removeprefix("keyword_"))
                    continue
                if child.type == "select":
                    branch = self.block(child, "select")
                    out["branches"].append(branch)
                if branch is None or child.type not in {"select", "from"}:
                    self.reasons.add("unsupported SQL set operation")
                    continue
                branch["byteOffset"]["end"] = child.end_byte
                self.walk(child, branch, depth + 1)
            return
        parent = node.parent.type
        if typ == "select":
            out["distinct"] = any(n.type == "keyword_distinct" for n in parts)
        elif typ == "term" and parent == "select_expression":
            self.add(out, "projections", _entry(node, node.child_by_field_name("value") or node))
        elif typ == "relation" and parts:
            self.add(out, "relations", _entry(node, parts[0]))
        elif typ == "object_reference" and parent in {"insert", "from"}:
            self.add(out, "relations", _entry(node, node))
        elif typ in {"join", "cross_join"}:
            keys = {n.type for n in parts}
            kind = next((k for k in ("left", "right", "full", "cross")
                         if "keyword_" + k in keys), "inner")
            condition = next((k for k in ("on", "using") if "keyword_" + k in keys), None)
            self.add(out, "joins", dict(position(node), kind=kind, condition=condition,
                                        natural="keyword_natural" in keys))
        elif typ in {"where", "having", "limit", "offset"} and parent in {"from", "update", "limit"}:
            out[typ] = True
        elif parent == "group_by" and not typ.startswith("keyword_"):
            self.add(out, "groupBy", _entry(node, node))
        elif typ == "order_target" and parts and node.parent.parent.type == "from":
            target = _entry(node, parts[0])
            for part in parts[1:]:
                if part.type == "direction" and part.named_child_count:
                    target["direction"] = part.named_child(0).type.removeprefix("keyword_")
                if part.type in {"keyword_first", "keyword_last"}:
                    target["nulls"] = part.type.removeprefix("keyword_")
            self.add(out, "orderBy", target)
        for child in parts:
            self.walk(child, out, depth + 1)


def query_shape(node: Node) -> dict:
    """Summarize a program or the nearest SQL statement around a selection."""
    result = []
    shape = _Shape()
    try:
        for _ in range(128):
            if node is None:
                raise ValueError("no enclosing SQL statement")
            if node.type in _BLOCKS or node.type == "program":
                break
            node = node.parent
        else:
            raise ValueError("SQL enclosing scope depth exceeded")
        if node.has_error:
            raise ValueError("SQL parse error")
        roots = shape.children(node) if node.type == "program" else [node]
        for root in roots:
            if root.type in _BLOCKS:
                result.append(shape.query(root, 0))
            else:
                shape.reasons.add("unsupported SQL statement")
    except ValueError as exc:
        shape.reasons.add(str(exc))
    return {"complete": not shape.reasons, "reasons": sorted(shape.reasons), "statements": result}
