"""Bounded, expression-only constants for JSON-compatible source facts."""
from __future__ import annotations

import json
import math
import re
from fractions import Fraction

from tree_sitter import Node

from .languages import canonical

_JS = {"javascript", "typescript", "tsx", "arkts"}
_NUMBER = {
    "number", "number_literal", "integer", "float", "int_literal", "float_literal",
    "integer_literal", "decimal_integer_literal", "hex_integer_literal",
    "binary_integer_literal", "octal_integer_literal", "decimal_floating_point_literal",
}
_KINDS = {type(None): "null", bool: "boolean", int: "integer", float: "float",
          str: "string", list: "array", dict: "object"}
_MAX_NODES = 256
_MAX_DEPTH = 32
_MAX_ITEMS = 32
_MAX_TEXT = 1024
_MAX_BYTES = 8192


class _Unknown(Exception):
    pass


def _text(node: Node) -> str:
    if node is None or (raw := node.text) is None:
        raise _Unknown("source text unavailable")
    return raw.decode("utf-8")


def _parts(node: Node) -> list[Node]:
    return [n for n in node.children if not n.is_extra]


def _go_shadows(node: Node) -> set[str]:
    """Go's grammar also labels shadowed predeclared names as true/false/nil."""
    scopes = set()
    for _ in range(128):
        scopes.add(node)
        if node.parent is None:
            break
        node = node.parent
    else:
        raise _Unknown("Go scope depth limit exceeded")
    if node.has_error:
        raise _Unknown("invalid Go declaration context")
    shadowed = set()
    stack = [node]
    remaining = 4096
    while stack:
        current = stack.pop()
        remaining -= current.child_count
        if remaining < 0:
            raise _Unknown("Go declaration check limit exceeded")
        kind = current.type
        if kind in {"var_spec", "const_spec", "parameter_declaration", "variadic_parameter_declaration",
                    "type_parameter_declaration", "type_spec", "type_alias", "function_declaration",
                    "import_spec"}:
            names = current.children_by_field_name("name")
        elif kind in {"short_var_declaration", "range_clause", "receive_statement", "type_switch_statement"}:
            left = current.child_by_field_name("alias" if kind == "type_switch_statement" else "left")
            if left and left.child_count > remaining:
                raise _Unknown("Go declaration check limit exceeded")
            names = left.named_children if left else ()
        else:
            names = ()
        for name in names:
            if name.end_byte - name.start_byte <= 5 and _text(name) in {"true", "false", "nil"}:
                shadowed.add(_text(name))
        # A sibling function's name is package-visible, its parameters and locals are not.
        if kind in {"function_declaration", "method_declaration", "func_literal", "block",
                    "if_statement", "for_statement", "communication_case"} and current not in scopes:
            continue
        stack.extend(current.named_children)
    return shadowed


def _literal_string(text: str, lang: str) -> str:
    quotes = "'\"" if lang in _JS or lang == "python" else "'" if lang == "sql" else '"'
    if (len(text) < 2 or text[0] not in quotes or text[-1] != text[0]
            or text[0] in text[1:-1] or any(c in text for c in ("\\", "\n", "\r"))):
        raise _Unknown("unsupported string syntax")
    if len(text) - 2 > _MAX_TEXT:
        raise _Unknown("string length limit exceeded")
    return text[1:-1]


def _integer(n: int, lang: str) -> int:
    # Keep results portable across int widths and JSON number consumers.
    bits = 53 if lang in _JS or lang == "python" else 15 if lang in {"c", "cpp"} else 31
    if not -(1 << bits) < n < (1 << bits):
        raise _Unknown("integer outside supported range")
    return n


def _exact_float(n: Fraction, lang: str) -> float:
    # Accept only exact, finite binary values. Rust can infer f32 from context.
    bits = 24 if lang == "rust" else 53
    if (abs(n) >= 2**bits or (n and abs(n) < Fraction(1, 2**bits))
            or n.denominator & (n.denominator - 1)
            or abs(n.numerator).bit_length() > bits):
        raise _Unknown("inexact or out-of-range floating point")
    return float(n)


def _number(text: str, lang: str):
    if len(text) > 80:
        raise _Unknown("numeric literal length limit exceeded")
    # Plain decimal tokens need neither normalization nor a radix search.
    # Leading zeroes and separators depend on the language.
    if text.isascii() and text.isdecimal() and (len(text) == 1 or text[0] != "0"):
        return _integer(int(text), lang)
    # The lexer has checked the separators. Reject suffixes and legacy
    # octal where parsing depends on strict mode or dialect.
    tok = text.lower()
    if lang not in {"sql", "c", "cpp"}:
        tok = tok.replace("_", "")
    sign = -1 if tok.startswith("-") else 1
    digits = tok.removeprefix("-")
    if re.fullmatch(r"0x[0-9a-f]+|0b[01]+|0o[0-7]+", digits) and lang != "sql":
        return _integer(sign * int(digits, 0), lang)
    if re.fullmatch(r"[0-9]+", digits):
        if len(digits) > 1 and digits.startswith("0"):
            if lang in {"java", "go", "c", "cpp"} and re.fullmatch(r"[0-7]+", digits):
                return _integer(sign * int(digits, 8), lang)
            raise _Unknown("ambiguous leading zero")
        return _integer(sign * int(digits), lang)
    if re.fullmatch(r"(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:e[+-]?[0-9]{1,2})?|[0-9]+e[+-]?[0-9]{1,2}", digits):
        if sign < 0 and not Fraction(digits):
            raise _Unknown("negative zero")
        return _exact_float(sign * Fraction(digits), lang)
    raise _Unknown("unsupported numeric literal")


def _arithmetic(op: str, a, b, lang: str):
    if type(a) not in (int, float) or type(b) not in (int, float):
        raise _Unknown("non-numeric operand")
    floating = float in (type(a), type(b))
    if floating:
        if lang == "rust" and type(a) is not type(b):
            raise _Unknown("mixed numeric types")
        a, b = Fraction(a), Fraction(b)
    if op in {"/", "//", "%"} and not b:
        raise _Unknown("division by zero")
    if op == "+":
        n = a + b
    elif op == "-":
        n = a - b
    elif op == "*":
        n = a * b
    elif op == "/" and lang != "sql":
        if floating or lang in _JS or lang == "python":
            n = Fraction(a, b)
            floating = True
        elif a % b == 0:
            n = a // b
        else:
            raise _Unknown("integer division would truncate")
    elif op == "//" and lang == "python" and not floating:
        n = a // b
    elif op == "%" and not floating and lang != "sql":
        # Python uses floor division. Other supported languages truncate to zero.
        n = a % b if lang == "python" else abs(a) % abs(b) * (-1 if a < 0 else 1)
    else:
        raise _Unknown("unsupported arithmetic operator")
    if (floating or lang in _JS) and n == 0 and (
            (op in {"*", "/"} and (a < 0 or b < 0)) or (op == "%" and a < 0)):
        raise _Unknown("negative zero")
    return _exact_float(n, lang) if floating else _integer(n, lang)


def _compare(op: str, a, b, lang: str) -> bool:
    if op in {"is", "is not"} and lang in {"python", "sql"} and b is None:
        return (a is None) == (op == "is")
    if type(a) is not type(b) or type(a) in (list, dict):
        raise _Unknown("comparison requires type information")
    if type(a) is str and lang not in _JS | {"python", "rust", "go"}:
        raise _Unknown("string comparison depends on language context")
    if a is None and lang in {"sql", "go"}:
        raise _Unknown("nullable comparison")
    if op in {"==", "===", "=", "!=", "!==", "<>"}:
        return (a == b) == (op in {"==", "===", "="})
    if type(a) in (int, float) and op in {"<", ">", "<=", ">="}:
        return {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
    raise _Unknown("unsupported ordering")


class _Evaluation:
    def __init__(self, lang: str, bindings: dict[str, dict], *, c_bool=None):
        self.lang = lang
        self.bindings = bindings
        self.remaining = _MAX_NODES
        self.go_shadows = None
        self.c_bool = c_bool

    def c_literal(self, node):
        if self.c_bool is None:
            # Standalone scalar() has no snapshot cache. Check the root once.
            from .predicates import c_bool_context
            root = node
            for _ in range(128):
                if root.parent is None:
                    break
                root = root.parent
            else:
                raise _Unknown("C declaration depth limit exceeded")
            self.c_bool = c_bool_context(root).__contains__
        if not self.c_bool(node.type) or node.type in self.bindings:
            raise _Unknown("possibly shadowed C boolean literal")
        return node.type == "true"

    def spend(self, depth: int):
        self.remaining -= 1
        if self.remaining < 0 or depth > _MAX_DEPTH:
            raise _Unknown("scalar evaluation limit exceeded")

    def checked(self, value, depth: int):
        """Validate and detach caller-supplied JSON, even repeated or cyclic input."""
        self.spend(depth)
        if type(value) is int:
            return _integer(value, self.lang)
        if type(value) is float and math.isfinite(value):
            if value == 0 and math.copysign(1, value) < 0:
                raise _Unknown("negative zero")
            return _exact_float(Fraction(value), self.lang)
        if type(value) is str and len(value) <= _MAX_TEXT:
            return value
        if type(value) is bool or value is None:
            return value
        if type(value) is list and len(value) <= _MAX_ITEMS:
            return [self.checked(v, depth + 1) for v in value]
        if type(value) is dict and len(value) <= _MAX_ITEMS:
            if all(type(k) is str and len(k) <= _MAX_TEXT for k in value):
                return {k: self.checked(v, depth + 1) for k, v in value.items()}
        raise _Unknown("unsupported binding value")

    def condition(self, value) -> bool:
        if type(value) is bool:
            return value
        if self.lang in {"c", "cpp"} and type(value) is int:
            return bool(value)
        raise _Unknown("condition requires a boolean")

    def predicate(self, result: bool):
        return int(result) if self.lang == "c" else result

    def binary(self, parts: list[Node], depth: int):
        if len(parts) != 3:
            raise _Unknown("unsupported compound expression")
        left, token, right = parts
        op = _text(token).lower()
        if self.lang == "sql" and op in {"||", "&&"}:
            raise _Unknown("unsupported SQL operator")
        a = self.visit(left, depth)
        if op == "??" and self.lang in _JS:
            return a if a is not None else self.visit(right, depth)
        if op in {"and", "&&", "or", "||"}:
            first = self.condition(a)
            stop = first == (op in {"or", "||"})
            if stop and self.lang not in {"sql", "cpp"}:
                return self.predicate(first)
            second = self.condition(self.visit(right, depth))
            return self.predicate(first if stop else second)
        b = self.visit(right, depth)
        if op in {"<", ">", "<=", ">=", "==", "===", "=", "!=", "!==", "<>", "is", "is not"}:
            return self.predicate(_compare(op, a, b, self.lang))
        return _arithmetic(op, a, b, self.lang)

    def choose(self, node: Node, parts: list[Node], depth: int):
        if node.type == "case":
            if (len(parts) != 8 or [parts[i].type for i in (0, 1, 3, 5, 7)] !=
                    ["keyword_case", "keyword_when", "keyword_then", "keyword_else", "keyword_end"]):
                raise _Unknown("unsupported SQL case")
            condition, yes, no = parts[2], parts[4], parts[6]
        elif self.lang == "python" and len(parts) == 5:
            yes, condition, no = parts[::2]
        else:
            condition, yes, no = (node.child_by_field_name(f)
                                  for f in ("condition", "consequence", "alternative"))
        if not (condition and yes and no):
            raise _Unknown("incomplete conditional")
        take_yes = self.condition(self.visit(condition, depth))
        if self.lang in _JS or self.lang == "python":
            return self.visit(yes if take_yes else no, depth)
        a, b = self.visit(yes, depth), self.visit(no, depth)
        if type(a) is not type(b):
            raise _Unknown("conditional requires type conversion")
        return a if take_yes else b

    def collection(self, node: Node, parts: list[Node], depth: int):
        entries = parts[1:-1]
        if len(entries) > 2 * _MAX_ITEMS:
            raise _Unknown("collection length limit exceeded")
        if any(n.type != "," for n in entries[1::2]) or any(not n.is_named for n in entries[::2]):
            raise _Unknown("unsupported collection syntax")
        if node.type in {"object", "dictionary"}:
            result = {}
            for pair in entries[::2]:
                self.spend(depth)
                if pair.type != "pair":
                    raise _Unknown("unsupported object member")
                key = pair.child_by_field_name("key")
                name = (_text(key) if key is not None and key.type == "property_identifier"
                        else self.visit(key, depth + 1))
                if (type(name) is not str or len(name) > _MAX_TEXT or "\\" in name
                        or name in result or (name == "__proto__" and self.lang in _JS)):
                    raise _Unknown("unsupported or duplicate object key")
                result[name] = self.visit(pair.child_by_field_name("value"), depth + 1)
            return result
        values = [self.visit(n, depth) for n in entries[::2]]
        if self.lang == "rust" and len({type(v) for v in values}) > 1:
            raise _Unknown("mixed array types")
        return values

    def visit(self, node: Node, depth: int):
        self.spend(depth)
        if node is None or node.has_error or node.is_missing:
            raise _Unknown("invalid expression")
        if node.child_count > _MAX_NODES:
            raise _Unknown("expression width limit exceeded")
        typ = node.type
        if typ == "field" and self.lang == "sql" and node.child_count == 1:
            return self.visit(node.child(0), depth + 1)
        if typ == "identifier":
            fact = self.bindings.get(_text(node))
            if (type(fact) is not dict or fact.get("complete") is not True or "value" not in fact
                    or _KINDS.get(type(fact["value"])) != fact.get("kind")):
                raise _Unknown("missing or incomplete binding")
            return self.checked(fact["value"], depth + 1)
        if self.lang == "go" and typ in {"true", "false", "nil"}:
            if self.go_shadows is None:
                self.go_shadows = _go_shadows(node)
            if typ in self.go_shadows or typ in self.bindings:
                raise _Unknown("possibly shadowed Go predeclared name")
        if self.lang == "c" and typ in {"true", "false"}:
            return self.c_literal(node)
        if typ in {"true", "false", "boolean_literal", "keyword_true", "keyword_false"}:
            return _text(node).lower() == "true"
        if typ in {"null", "null_literal", "none", "nil", "keyword_null"}:
            return None
        if typ in _NUMBER:
            return _number(_text(node), self.lang)
        if typ == "literal" and self.lang == "sql":
            text = _text(node)
            if text.lower() in {"true", "false", "null"}:
                return {"true": True, "false": False, "null": None}[text.lower()]
            if not text.startswith("'"):
                return _number(text, self.lang)
        if typ in {"string", "string_literal", "interpreted_string_literal", "literal"}:
            return _literal_string(_text(node), self.lang)
        parts = _parts(node)
        depth += 1
        if len(parts) == 3 and (typ == "parenthesized_expression"
                                or (typ == "block" and self.lang == "rust")):
            return self.visit(parts[1], depth)
        if typ == "else_clause" and self.lang == "rust" and len(parts) == 2:
            return self.visit(parts[1], depth)
        if typ == "literal_element" and self.lang == "go" and len(parts) == 1:
            return self.visit(parts[0], depth)
        if typ in {"ternary_expression", "conditional_expression", "if_expression", "case"}:
            return self.choose(node, parts, depth)
        if typ in {"binary_expression", "binary_operator", "boolean_operator", "comparison_operator"}:
            return self.binary(parts, depth)
        if typ in {"unary_expression", "unary_operator", "not_operator"} and len(parts) == 2:
            op = _text(parts[0]).lower()
            value = self.visit(parts[1], depth)
            if op == "not" or (op == "!" and self.lang != "sql"):
                return self.predicate(not self.condition(value))
            if op in {"+", "-"} and type(value) in (int, float):
                if op == "-" and value == 0 and (self.lang in _JS or type(value) is float):
                    raise _Unknown("negative zero")
                return -value if op == "-" else value
        if typ in {"list", "dictionary", "array", "object", "array_expression"}:
            return self.collection(node, parts, depth)
        if (typ in {"array_access", "subscript", "subscript_expression", "index_expression"}
                and len(parts) == 4 and parts[1].type == "[" and parts[3].type == "]"):
            container = self.visit(parts[0], depth)
            key = self.visit(parts[2], depth)
            if type(container) is list and type(key) is int:
                low = -len(container) if self.lang == "python" else 0
                if low <= key < len(container):
                    return container[key]
            if type(container) is dict and type(key) is str and key in container:
                return container[key]
            raise _Unknown("unsupported or missing collection index")
        if (typ == "member_expression" and self.lang in _JS and len(parts) == 3
                and parts[1].type == "." and parts[2].type == "property_identifier"):
            # Only own data properties. No prototype lookup or accessors.
            container = self.visit(parts[0], depth)
            key = _text(parts[2])
            if type(container) is dict and key in container:
                return container[key]
            if type(container) is list and key == "length":
                return len(container)
        if typ == "array_creation_expression":
            dims = node.child_by_field_name("dimensions")
            body = node.child_by_field_name("value")
            if body is not None and dims is not None and _text(dims) == "[]":
                return self.visit(body, depth)
        if typ in {"array_initializer", "composite_literal"}:
            body, decl = node, node.parent
            if self.lang == "go":
                body, decl = node.child_by_field_name("body"), node
                expected = {"[]int": int, "[]bool": bool, "[]string": str}
            elif decl is not None and decl.type == "variable_declarator":
                decl = decl.parent
                expected = {"int[]": int, "boolean[]": bool, "String[]": str}
            elif decl is not None and decl.type == "array_creation_expression":
                expected = {"int": int, "boolean": bool, "String": str}
            else:
                raise _Unknown("unsupported array initializer")
            kind = decl.child_by_field_name("type") if decl is not None else None
            if (body is not None and body.child_count <= _MAX_NODES and kind is not None
                    and kind.end_byte - kind.start_byte <= 16 and _text(kind) in expected):
                values = self.collection(body, _parts(body), depth)
                element = expected[_text(kind)]
                if all(type(v) is element for v in values):
                    return values
        raise _Unknown("unsupported scalar expression")


def scalar(node: Node, lang: str, *, bindings: dict[str, dict] | None = None, c_bool=None) -> dict:
    """Evaluate a bounded literal expression under caller-provided known facts.

    This does not infer declaration types, resolve names, expand macros or execute
    target code. The caller handles conversions at assignment or call boundaries.
    """
    try:
        lang = canonical(lang)
        if bindings is not None and type(bindings) is not dict:
            raise _Unknown("invalid bindings")
        if node is None or node.end_byte - node.start_byte > 16384:
            raise _Unknown("invalid or oversized expression")
        value = _Evaluation(lang, bindings if bindings is not None else {}, c_bool=c_bool).visit(node, 0)
        # A 53-bit integer fits in 16 decimal digits plus its sign. Each
        # ASCII character needs at most six bytes with JSON escaping.
        bounded = ((_MAX_BYTES >= 17 and (value is None or type(value) is bool
                                          or type(value) is int and value.bit_length() <= 53))
                   or (type(value) is str and value.isascii() and 6 * len(value) + 2 <= _MAX_BYTES))
        if not bounded and len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode()) > _MAX_BYTES:
            raise _Unknown("scalar result size limit exceeded")
        return {"complete": True, "reasons": [], "kind": _KINDS[type(value)], "value": value}
    except _Unknown as exc:
        reason = str(exc)
    except (ValueError, OverflowError, RecursionError):
        reason = "invalid or unsupported scalar value"
    return {"complete": False, "reasons": [reason], "kind": "unknown"}
