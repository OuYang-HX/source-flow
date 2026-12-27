"""Value rules for a small, non-executing Java expression language."""
from __future__ import annotations

from tree_sitter import Node

from .model import MAX_LENGTH, Value, children, concat, join, literal, text, unknown
from .symbols import Owner, Symbols

_ESCAPES = {
    "b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", "s": " ",
    '"': '"', "'": "'", "\\": "\\",
}
_MAX_DEPTH = 48
_MAX_CACHE_SIZE = 1024
_MAX_WORK = 4096


def _unsafe_condition(node: Node) -> bool:
    # A condition may rebind a parameter or introduce a pattern variable.
    # This matters inside static summaries, which do not run the local flow.
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type in {
            "assignment_expression", "update_expression", "instanceof_expression",
            "lambda_expression", "switch_expression",
        }:
            return True
        stack.extend(children(current))
    return False


def _string(raw: str) -> Value:
    # Java Unicode escapes are handled before tokenization. The source loader
    # excludes them even in comments. Ordinary string escapes are handled here.
    if raw.startswith('"""'):
        return unknown("text block")
    s = raw[1:-1]
    if "\\" not in s:
        return literal(s)
    if len(s) > MAX_LENGTH * 4:
        return unknown("string length limit exceeded")
    result = []
    i = 0
    while i < len(s):
        c = s[i]
        i += 1
        if c != "\\":
            result.append(c)
        elif i < len(s) and s[i] in _ESCAPES:
            result.append(_ESCAPES[s[i]])
            i += 1
        elif i < len(s) and s[i] in "01234567":
            start = i
            stop = min(len(s), i + (3 if s[i] in "0123" else 2))
            while i < stop and s[i] in "01234567":
                i += 1
            result.append(chr(int(s[start:i], 8)))
        else:
            return unknown("unsupported string escape")
    return literal("".join(result))


class Expressions:
    """Declaration caches live inside one immutable source snapshot."""

    def __init__(self, symbols: Symbols):
        self.symbols = symbols
        self._cache: dict[tuple, Value] = {}
        self._active: set[Node] = set()
        self._remaining = 0

    def _binding(self, owner: Owner, expr: Node, env: dict[str, Value], depth: int) -> Value:
        if expr in self._active:
            return unknown("cyclic definition")
        # Index a call result by the declaration AND the full argument values.
        key = (expr, tuple(env.items()))
        if key in self._cache:
            return self._cache[key]
        self._active.add(expr)
        try:
            value = self.calculate(owner, expr, env, depth + 1)
        finally:
            self._active.remove(expr)
        if len(self._cache) < _MAX_CACHE_SIZE and not value.reason:
            self._cache[key] = value
        return value

    def calculate(self, owner: Owner, node: Node, env: dict[str, Value], depth: int = 0) -> Value:
        if depth == 0:
            self._remaining = _MAX_WORK
        self._remaining -= 1
        if self._remaining < 0:
            return unknown("expression work limit exceeded")
        if depth >= _MAX_DEPTH:
            return unknown("expression depth limit exceeded")

        def sub(n: Node) -> Value:
            return self.calculate(owner, n, env, depth + 1)

        kind = node.type
        field = node.child_by_field_name
        # A static final initialized at run time may still be null when
        # another initializer reads it. Do not assume class initialization
        # order. Only propagate simple constant expressions through fields.
        if owner.in_field and kind in {"method_invocation", "ternary_expression"}:
            detail = text(field("name")) + "()" if kind == "method_invocation" else "conditional"
            return unknown(f"unsupported field initializer: {detail}")
        if kind == "string_literal":
            return _string(text(node))
        if kind == "parenthesized_expression":
            return sub(children(node)[0])
        if kind == "binary_expression" and text(field("operator")) == "+":
            left = sub(field("left"))
            if left.reason:
                return left
            return concat(left, sub(field("right")))
        if kind == "ternary_expression":
            # Do not assume branch conditions are true, or correlate branches.
            condition = field("condition")
            if _unsafe_condition(condition):
                return unknown("unsupported conditional effects")
            if condition.type == "true":
                return sub(field("consequence"))
            if condition.type == "false":
                return sub(field("alternative"))
            yes = sub(field("consequence"))
            return yes if yes.reason else join(yes, sub(field("alternative")))
        if kind not in {"identifier", "field_access", "method_invocation"}:
            return unknown(f"unsupported expression: {kind}")
        if kind == "identifier" and text(node) in env:
            return env[text(node)]

        receiver = field("object")
        qualifier = text(receiver) if receiver else None
        if kind == "method_invocation":
            name = text(field("name"))
            args = children(field("arguments"))
            if field("type_arguments"):
                return unknown("explicit type arguments")
            if receiver and name == "concat" and len(args) == 1:
                # Only apply String.concat to an already proven string value.
                obj = sub(receiver)
                if not obj.reason:
                    return concat(obj, sub(args[0]))
        if qualifier and qualifier.split(".", 1)[0].strip() in env:
            return unknown("instance or shadowed qualifier")
        if kind != "method_invocation":
            name = text(node if kind == "identifier" else field("field"))
            resolved = self.symbols.field(owner, qualifier, name)
            if isinstance(resolved, str):
                return unknown(resolved)
            declaring, expr = resolved
            return self._binding(declaring, expr, {}, depth)

        method = self.symbols.method(owner, qualifier, name, len(args))
        if isinstance(method, str):
            return unknown(f"{method}: {name}()")
        declaring, params, expr = method
        bindings = {}
        for param, arg in zip(params, args, strict=True):
            v = sub(arg)
            if v.reason:
                return v
            bindings[param] = v
        return self._binding(declaring, expr, bindings, depth)
