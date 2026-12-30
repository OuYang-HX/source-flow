"""Fixed-arity Java invocation for a closed integral overload set.

Only declared operand types enter dispatch. The same small value can come
from a byte, char, int or long. Constant narrowing at assignment sites does
not apply to invocation arguments (JLS 5.3, 15.12.2).
"""
from __future__ import annotations

from .conversions import _literal
from .direct_calls import Unresolved, _require, arguments
from .model import children
from .predicates import JAVA_STORAGE, parts
from .typed_calls import TypedCalls

_TO = {"byte": {"byte", "short", "int", "long"}, "short": {"short", "int", "long"},
       "char": {"char", "int", "long"}, "int": {"int", "long"}, "long": {"long"},
       "boolean": {"boolean"}}


def _argument(query, file, node, depth=0, *, updates=False):
    kind = node.type
    _require(node.child_count <= 32 and node.end_byte-node.start_byte <= 4096,
             "large Java invocation argument")
    query._step(depth)
    if updates and kind in {"assignment_expression", "update_expression"}:
        from .integer_writes import target
        left = target(node)
        _require(left and left.type == "identifier", "expected local integer target")
        token = query.expr(file, left, depth+1).token
        _require(token in JAVA_STORAGE, "expected integral target")
        return token
    if kind == "cast_expression":
        hint = node.child_by_field_name("type")
        _require(hint and hint.type == "integral_type", "unsupported cast")
        return query.declared(file, hint, depth+1).token
    if kind == "parenthesized_expression":
        items = children(node)
        _require(len(items) == 1, "expected a single parenthesized argument")
        return _argument(query, file, items[0], depth+1, updates=updates)
    if kind == "unary_expression":
        items = parts(node)
        _require(len(items) == 2 and items[0].type in {"+", "-", "~"}, "unsupported unary operator")
        if items[0].type == "-" and items[1].type == "decimal_integer_literal":
            try:
                return _literal("java", items[1], True).typ.name
            except ValueError:
                raise Unresolved("out of range unary argument") from None
        operand = _argument(query, file, items[1], depth+1, updates=updates)
        _require(operand in JAVA_STORAGE, "not an integral operand")
        return "long" if operand == "long" else "int"
    if kind == "binary_expression":
        items = parts(node)
        _require(len(items) == 3, "unsupported Java binary expression")
        op = items[1].type
        a, b = (_argument(query, file, n, depth+1, updates=updates) for n in (items[0], items[2]))
        _require(a in JAVA_STORAGE and b in JAVA_STORAGE, "not an integral pair")
        if op in {"==", "!=", "<", "<=", ">", ">="}:
            return "boolean"
        if op in {"<<", ">>", ">>>"}:
            return "long" if a == "long" else "int"
        _require(op in {"+", "-", "*", "/", "%", "&", "|", "^"}, "unsupported operator")
        return "long" if "long" in (a, b) else "int"
    return query.expr(file, node, depth+1).token


def _fits(src, dst):
    return all(b in _TO.get(a, ()) for a, b in zip(src, dst, strict=True))


class IntegerCalls(TypedCalls):
    updates = False

    def _select(self, file, node, query, source, choices):
        _require(0 < len(choices) <= 32, "unresolved or excessive Java overloads")
        actual = arguments(node, "java")
        _require(len(actual) <= 16, "excessive Java invocation arity")
        # Validate all signatures before ruling out arity. Keep the existing
        # exact resolver for any group outside this narrow conversion model.
        declared = [(m, self._signature(source, m)) for m in choices]
        signatures = []
        for method, params in declared:
            if len(params) != len(actual):
                continue
            types = []
            for param in params:
                decl = param.parent
                _require(not decl.child_by_field_name("dimensions"), "unsupported array parameter")
                hint = decl.child_by_field_name("type")
                if not hint or hint.type not in {"integral_type", "boolean_type"}:
                    return super()._select(file, node, query, source, choices)
                types.append(query.declared(source, hint).token)
            signatures.append((method, tuple(types)))
        _require(signatures, "argument count mismatch")
        supplied = tuple(_argument(query, file, n, updates=self.updates) for n in actual)
        possible = [(m, t) for m, t in signatures if _fits(supplied, t)]
        winners = [m for m, t in possible if all(_fits(t, other) for _, other in possible)]
        _require(len(winners) == 1, "no unique most specific integral overload")
        return winners[0]
