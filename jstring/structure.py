"""Bounded syntax and name-based navigation over explicitly supplied trees."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator

from tree_sitter import Node

from .engine import Evaluator
from .decision_errors import Exhausted, is_strict
from .languages import analysis_group
from .review_scope import _FUNCTIONS, _IDENTIFIERS, _names


FUNCTIONS = _FUNCTIONS | {"lambda", "lambda_expression", "closure_expression", "func_literal"}
CALLS = {"call", "call_expression", "method_invocation", "invocation",
         "new_expression", "object_creation_expression"}


def position(node: Node) -> dict:
    return {"line": node.start_point.row + 1,
            "byteOffset": {"start": node.start_byte, "end": node.end_byte}}


def enclosing(node: Node) -> Node:
    for _ in range(128):
        if node.type in FUNCTIONS:
            return node
        parent = node.parent
        if parent is None:
            return node
        node = parent
    raise (Exhausted if is_strict() else ValueError)("enclosing scope depth exceeded")


def _name(node: Node | None) -> str | None:
    if node is None or node.type not in _IDENTIFIERS or node.end_byte - node.start_byte > 256:
        return None
    return node.text.decode("utf-8")


def function_name(node: Node, lang: str) -> str | None:
    parts = _names(node, lang) if node.type in FUNCTIONS else ()
    return _name(parts[-1]) if parts else None


def syntax(node: Node, unit: Node, lang: str) -> dict:
    parent = node.parent
    result = {"complete": True, "reasons": [], "kind": node.type,
              "parent": parent.type if parent else None, "children": node.named_child_count,
              "unit": dict(position(unit), kind=unit.type, name=function_name(unit, lang))}
    if lang == "sql":
        from .query_shape import query_shape
        query = query_shape(node)
        result.update(query=query, complete=query["complete"], reasons=query["reasons"])
    return result


def _callee(node: Node) -> str | None:
    target = (node.child_by_field_name("function") or node.child_by_field_name("name")
              or node.child_by_field_name("constructor") or node.child_by_field_name("type"))
    if target is None and node.type == "invocation":
        target = node.named_child(0)
    if target and target.type in {"member_expression", "field_expression", "selector_expression",
                                   "scoped_identifier", "qualified_identifier", "attribute",
                                   "object_reference", "generic_function"}:
        for field in ("name", "property", "field", "attribute", "function"):
            if leaf := target.child_by_field_name(field):
                return _name(leaf)
        return _name(target.named_child(0)) if target.named_child_count == 1 else None
    return _name(target)


class SyntaxIndexExhausted(ValueError):
    """Syntax traversal exceeded its size bound."""


def _walk(root: Node, limit: int, *, functions_only: bool = False) -> Iterator[tuple[Node, Node]]:
    """Yield declarations and calls, visiting each syntax node at most once."""
    stack = [(root, root)]
    while stack:
        node, owner = stack.pop()
        limit -= 1
        function = node.type in FUNCTIONS
        if function:
            owner = node
        count = node.named_child_count
        if limit < len(stack) + count or node.child_count > 32768:
            raise SyntaxIndexExhausted("syntax index node limit exceeded")
        if function or not functions_only:
            yield node, owner
        if count:
            for child in reversed(node.named_children):
                if not child.is_extra:
                    stack.append((child, owner))


def units(root: Node, *, max_nodes: int = 200_000) -> Iterator[Node]:
    """Enumerate functions, falling back to a module for files without any."""
    found = False
    for node, _ in _walk(root, max_nodes, functions_only=True):
        found = True
        yield node
    if not found:
        yield root


class CallIndex:
    """One level of syntactic candidates. Names are not dispatch resolutions."""

    def __init__(self, evaluator: Evaluator, group: str, *, max_nodes: int = 200_000):
        self.definitions = defaultdict(list)
        self.references = defaultdict(list)
        self.outgoing = defaultdict(list)
        self.errors = []
        for file in sorted(evaluator.files()):
            lang = evaluator.language_of(file)
            if not lang or analysis_group(lang) != group:
                continue
            root = evaluator.root_of(file)
            if root is None:
                self.errors.append("source unavailable")
                continue
            try:
                for node, owner in _walk(root, max_nodes):
                    max_nodes -= 1
                    if node.type in FUNCTIONS:
                        if name := function_name(node, lang):
                            self.definitions[name].append((file, node))
                    elif node.type in CALLS:
                        name = _callee(node)
                        self.outgoing[owner].append((name, node))
                        if name:
                            self.references[name].append((file, node))
            except ValueError as exc:
                self.errors.append(str(exc))
                break

    def describe(self, unit: Node, lang: str) -> dict:
        reasons = set(self.errors)
        sites = []
        calls = self.outgoing[unit]
        if len(calls) > 64:
            reasons.add("call site limit exceeded")
        for name, node in calls[:64]:
            matches = self.definitions.get(name, ())
            if not name:
                reasons.add("dynamic callee")
            if len(matches) > 8:
                reasons.add("candidate limit exceeded")
            args = node.child_by_field_name("arguments")
            arity = None
            if args and args.named_child_count <= 256:
                arity = sum(not n.is_extra for n in args.named_children)
            sites.append(dict(position(node), name=name, arity=arity,
                              candidates=[dict(position(n), file=f) for f, n in matches[:8]]))
        local_name = function_name(unit, lang)
        incoming = self.references.get(local_name, ())
        if len(incoming) > 64:
            reasons.add("reference limit exceeded")
        return {"complete": not reasons, "reasons": sorted(reasons), "basis": "syntactic-name",
                "sites": sites, "callCount": len(calls), "referenceCount": len(incoming),
                "references": [dict(position(n), file=f) for f, n in incoming[:64]]}
