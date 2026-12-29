"""Interpret short literal numbers in a closed teaching call and compare one format."""
from __future__ import annotations

from dataclasses import dataclass
import re

from tree_sitter import Node

from .direct_calls import _require
from .model import children
from .predicates import parts
from .structure import enclosing, position


@dataclass(frozen=True, slots=True, repr=False)
class NumberFormatContract:
    """Expected byte order or explicit radix for the very same literal and parser."""

    file: str
    expression: Node
    expected: str | int


_ORDERS = {"big", "little"}
_CODING = re.compile(rb"^[ \t\f]*#.*?coding[:=][ \t]*([-_.a-zA-Z0-9]+)")
_NAME = re.compile(rb"[A-Za-z_][A-Za-z0-9_]{0,62}")
_LIMIT = "numeric format budget exceeded"


def _return(body, node):
    statements = children(body)
    _require(len(statements) == 1 and statements[0].type == "return_statement"
             and children(statements[0]) == [node], "expected an isolated return expression")


def _python(root, scope, node, raw):
    # A closed body and ASCII identifiers make all potential local bindings
    # visible, including declarations that would only run after the return.
    _require(b"\r" not in raw.replace(b"\r\n", b""), "unsupported Python line ending")
    for line in raw.split(b"\n", 2)[:2]:
        cookie = _CODING.match(line)
        _require(not cookie or cookie[1].lower() in {b"utf-8", b"utf8"}, "unsupported Python encoding")
    if scope == root:
        statements = children(root)
        _require(len(statements) == 1 and statements[0].type == "expression_statement"
                 and children(statements[0]) == [node], "expected an isolated module expression")
    else:
        signature = parts(scope)
        _require(children(root) == [scope] and scope.type == "function_definition"
                 and [p.type for p in signature] == ["def", "identifier", "parameters", ":", "block"],
                 "unsupported Python binding context")
        params = children(signature[2])
        _require(len(params) <= 16 and len({p.text for p in params}) == len(params),
                 "uncertain parameter binding")
        _require(all(p.type == "identifier" and _NAME.fullmatch(p.text)
                     and p.text not in {b"int", b"__builtins__", b"__debug__"}
                     for p in [signature[1], *params]), "unconfirmed builtin int")
        _return(signature[4], node)
    tokens = parts(node)
    _require(node.type == "call" and len(tokens) == 2 and tokens[1].type == "argument_list",
             "expected a direct Python call")
    function = tokens[0]
    if function.type == "identifier" and function.text == b"int":
        return "radix", children(tokens[1])
    _require(function.type == "attribute" and function.text == b"int.from_bytes",
             "expected builtin int or int.from_bytes")
    return "byte-order", children(tokens[1])


def _java(root, scope, node):
    classes = children(root)
    _require(len(classes) == 1 and classes[0].type == "class_declaration",
             "expected one ordinary Java class without imports")
    owner = parts(classes[0])
    if owner[0].type == "modifiers":
        _require(owner.pop(0).text == b"final")
    _require([p.type for p in owner] == ["class", "identifier", "class_body"]
             and _NAME.fullmatch(owner[1].text) and owner[1].text not in {b"Integer", b"java"}
             and children(owner[2]) == [scope] and scope.type == "method_declaration",
             "unconfirmed java.lang.Integer binding")
    signature = parts(scope)
    if signature[0].type == "modifiers":
        _require(signature.pop(0).text == b"static")
    _require([p.type for p in signature] == ["integral_type", "identifier", "formal_parameters", "block"]
             and signature[0].text == b"int" and not children(signature[2]),
             "expected a parameterless int method")
    _return(signature[3], node)
    tokens = parts(node)
    _require(node.type == "method_invocation" and len(tokens) == 4 and tokens[1].type == "."
             and tokens[0].text in {b"Integer", b"java.lang.Integer"} and tokens[2].text == b"parseInt"
             and tokens[3].type == "argument_list", "expected Integer.parseInt")
    return "radix", children(tokens[3])


def _text(node, python):
    _require(node.type == ("string" if python else "string_literal"), "expected one literal string")
    raw = node.text
    _require(2 <= len(raw) <= 34, _LIMIT)
    _require(raw[0] in b"'\"" and raw[0] == raw[-1] and re.fullmatch(rb"[a-zA-Z0-9 +\-]*", raw[1:-1]),
             "unsupported numeric text spelling")
    return raw[1:-1]


def _options(args, first, allowed):
    options = {}
    for index, arg in enumerate(args):
        if arg.type == "keyword_argument":
            items = parts(arg)
            _require(len(items) == 3 and items[1].type == "=" and items[0].text in allowed,
                     "unsupported format keyword")
            name, value = items[0].text, items[2]
        else:
            _require(index == 0, "unsupported positional format argument")
            name, value = first, arg
        _require(name not in options, "repeated format argument")
        options[name] = value
    return options


def _radix(args, python):
    _require(1 <= len(args) <= 2, "expected a literal and an optional base")
    payload = _text(args[0], python)
    base = 10
    if len(args) == 2:
        option = _options(args[1:], b"base", {b"base"})[b"base"] if python else args[1]
        _require(option.type == ("integer" if python else "decimal_integer_literal")
                 and re.fullmatch(rb"0|[1-9][0-9]?", option.text), "expected a small decimal radix")
        base = int(option.text)
        _require(not python or base != 0, "automatic radix outside model")
    return payload, base if 2 <= base <= 36 else None, False


def _octets(args):
    _require(1 <= len(args) <= 3 and args[0].type == "string", "expected one byte literal")
    raw = args[0].text
    _require(3 <= len(raw) <= 35, _LIMIT)
    _require(raw[0] in b"bB" and raw[1] in b"'\"" and raw[1] == raw[-1], "expected literal bytes")
    data = bytearray()
    i = 2
    while i < len(raw) - 1:
        _require(len(data) < 8, _LIMIT)
        if raw[i] == 92:
            escape = raw[i:i + 4]
            _require(re.fullmatch(rb"\\x[0-9a-fA-F]{2}", escape), "unsupported byte escape")
            data.append(int(escape[2:], 16))
            i += 4
        else:
            _require(32 <= raw[i] <= 126 and raw[i] != raw[1], "unsupported byte spelling")
            data.append(raw[i])
            i += 1
    _require(data, "empty byte sequence outside model")
    options = _options(args[1:], b"byteorder", {b"byteorder", b"signed"})
    order = _text(options[b"byteorder"], True).decode() if b"byteorder" in options else "big"
    flag = options.get(b"signed")
    _require(flag is None or flag.type in {"true", "false"}, "expected literal signedness")
    return bytes(data), order if order in _ORDERS else None, flag is not None and flag.type == "true"


def _digits(payload, base, python):
    text = payload.lower()
    if python:
        text = text.strip(b" ")
    negative = text.startswith(b"-")
    if text.startswith((b"+", b"-")):
        text = text[1:]
    if python and base in {2, 8, 16}:
        text = text.removeprefix({2: b"0b", 8: b"0o", 16: b"0x"}[base])
    if not text:
        return None
    number = 0
    for token in text:
        digit = b"0123456789abcdefghijklmnopqrstuvwxyz".find(bytes([token]))
        if not 0 <= digit < base:
            return None
        number = number * base + digit
    result = -number if negative else number
    return result if python or -(2 ** 31) <= result < 2 ** 31 else None


def _value(family, payload, fmt, signed, python):
    if fmt is None:
        return None
    if family == "radix":
        return _digits(payload, fmt, python)
    octets = payload if fmt == "big" else payload[::-1]
    total = 0
    for octet in octets:
        total = total * 256 + octet
    if signed and octets[0] >= 128:
        total -= 1 << (8 * len(octets))
    return total


def _expected(contract, file, node, family):
    _require(type(contract) is NumberFormatContract and type(contract.file) is str and contract.file == file
             and isinstance(contract.expression, Node) and contract.expression == node,
             "numeric contract target mismatch")
    fmt = contract.expected
    if family == "radix":
        _require(type(fmt) is int and 2 <= fmt <= 36, "expected an explicit radix from 2 to 36")
    else:
        _require(type(fmt) is str and len(fmt) <= 6 and fmt in _ORDERS, "expected a byte order")
    return fmt


def describe(flow, file: str, node: Node, unit, *, contract: NumberFormatContract | None = None) -> dict:
    """Observe one literal call. An invalid conversion has no numeric value."""
    report = dict(kind="number-format", status="unknown", complete=False, reasons=[], assumptions=[])
    if contract is not None:
        report.update(comparison="unknown", expectedStatus="unknown")
    try:
        ev = flow.ev
        _require(type(file) is str and len(file) <= 512 and isinstance(node, Node)
                 and node.type in {"call", "method_invocation"} and unit and unit.lang in {"python", "java"}
                 and ev.language_of(file) == unit.lang and len(ev._roots) == 1 and not ev._errors
                 and ev.exact_node(file, *node.byte_range) == node, "expected an exact single-file call")
        root, raw = ev.root_of(file), ev._data[file]
        _require(len(raw) <= 16384 and root.descendant_count <= 2048
                 and node.end_byte - node.start_byte <= 256 and node.descendant_count <= 128, _LIMIT)
        _require(enclosing(node) == unit.node and b"\0" not in raw and b"\x1a" not in raw,
                 "unsupported numeric call context")
        python = unit.lang == "python"
        if python:
            family, args = _python(root, unit.node, node, raw)
            assumptions = ["Python 3.13 standard int", "ordinary module namespace"]
        else:
            family, args = _java(root, unit.node, node)
            assumptions = ["closed Java 21 source unit", "standard java.lang.Integer"]
        payload, fmt, signed = _octets(args) if family == "byte-order" else _radix(args, python)
        actual = _value(family, payload, fmt, signed, python)
        if contract is not None:
            required = _expected(contract, file, node, family)
            expected = _value(family, payload, required, signed, python)
            report["expectedStatus"] = "invalid" if expected is None else "value"
            if expected is not None:
                report["expectedValue"] = str(expected)
            report["comparison"] = ("invalid" if actual is None or expected is None else
                                    "same-format" if fmt == required else
                                    "same-value" if actual == expected else "different-value")
        report.update(complete=True, family=family, format=fmt, assumptions=assumptions,
                      byteOffset=position(node)["byteOffset"], status="invalid" if actual is None else "value")
        if family == "byte-order":
            report["signed"] = signed
        if actual is not None:
            report["value"] = str(actual)
    except ValueError as exc:
        report["reasons"] = [str(exc)]
    return report
