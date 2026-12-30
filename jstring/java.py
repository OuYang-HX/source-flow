"""Java-only binding and local flow over the Java subset of a snapshot."""
from __future__ import annotations

from collections import defaultdict
from tree_sitter import Node

from .decision_errors import require_individual
from .expressions import Expressions
from .flow import evaluate_locals
from .model import Value, unknown
from .symbols import Symbols

_METHODS = {"method_declaration", "constructor_declaration"}
_BOUNDARIES = {
    "lambda_expression", "class_body", "enum_body", "static_initializer",
    "annotation", "marker_annotation", "element_value_pair", "method_reference",
    "switch_expression",
}
_EXPRESSIONS = {
    "string_literal", "identifier", "field_access", "method_invocation",
    "binary_expression", "parenthesized_expression", "ternary_expression",
}


def _context(target: Node) -> Node | str:
    if target.type not in _EXPRESSIONS:
        return "not a supported string expression: " + target.type
    p = target.parent
    if target.type == "identifier" and p is not None:
        if (p.child_by_field_name("name") == target
                or p.child_by_field_name("field") == target
                or (p.type == "assignment_expression" and p.child_by_field_name("left") == target)):
            return "expected a read expression, not a declaration, selector or assignment target"
    while p is not None:
        if p.type in _METHODS:
            body = p.child_by_field_name("body")
            if not body or target.start_byte < body.start_byte:
                return "outside method body"
            return p
        if p.type in {"field_declaration", "constant_declaration"}:
            return p
        if p.type in _BOUNDARIES:
            return "unsupported context: " + p.type
        p = p.parent
    return "no enclosing method or field"


class Java:
    def __init__(self, roots: dict[str, Node], *, incomplete=False):
        self._symbols = Symbols(roots, incomplete=incomplete)
        self._expr = Expressions(self._symbols)

    @property
    def symbols(self) -> Symbols:
        return self._symbols

    def evaluate(self, file: str, targets: list[Node]) -> dict[Node, Value]:
        results = {}
        grouped = defaultdict(list)
        for node in targets:
            ctx = _context(node)
            if isinstance(ctx, str):
                results[node] = unknown(ctx)
            else:
                grouped[ctx].append(node)
        for ctx, nodes in grouped.items():
            owner = self._symbols.owner(file, ctx)
            if isinstance(owner, str):
                results.update((n, unknown(owner)) for n in nodes)
                continue

            def evaluate(node, env):
                return self._expr.calculate(owner, node, env)
            try:
                if ctx.type in _METHODS:
                    results.update(evaluate_locals(ctx, nodes, evaluate))
                else:
                    results.update((n, evaluate(n, {})) for n in nodes)
            except RecursionError:
                require_individual()
                results.update((n, unknown("structure nesting limit exceeded")) for n in nodes)
        return results
