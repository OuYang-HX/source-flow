"""Portable C23 and C++23 counts of selected, explicitly encoded literal arrays."""
from __future__ import annotations

import re

from tree_sitter import Node

from .direct_calls import Unresolved, _require
from .predicates import parts
from .structure import position
from .units_of_text import TextRequirement, _comparison, _unknown


_STANDARDS = {"c": "C23", "cpp": "C++23"}
_HEX = re.compile(rb"[0-9A-Fa-f]+")
_BASIC = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 _.,:+-/"
_SPLICE = re.compile(rb"\\[ \t\v\f]*[\r\n]")
_LIMIT = "portable text inspection limit exceeded"
_TYPES = {b"int", b"unsigned", b"unsigned int", b"long", b"unsigned long", b"unsigned long int"}


def _shape(nodes, *expected):
    return tuple(n.type for n in nodes) == expected


def _scope(ev, file, node, unit):
    lang = ev.language_of(file)
    root = ev.root_of(file)
    _require(lang in _STANDARDS and getattr(unit, "lang", None) == lang
             and root and root.type == "translation_unit" and not root.has_error
             and len(ev._roots) == 1 and not ev._errors, "expected a single C or C++ translation unit")
    data = ev._data[file]
    _require(len(data) <= 16384 and root.descendant_count <= 4096
             and node.end_byte - node.start_byte <= 4096 and node.descendant_count <= 2048, _LIMIT)
    _require(ev.exact_node(file, *node.byte_range) == node, "text operation outside snapshot")
    _require(not any(token in data for token in (b"\0", b"#", b"%:", b"??"))
             and not _SPLICE.search(data) and not re.search(rb"\r(?!\n)", data),
             "unsupported preprocessing or source spelling")
    top = parts(root)
    _require(_shape(top, "function_definition") and top[0] == unit.node, "expected one ordinary function")
    items = parts(top[0])
    if items and items[0].type == "storage_class_specifier" and items[0].text == b"static":
        items = items[1:]
    _require(len(items) == 3 and items[0].type in {"primitive_type", "sized_type_specifier"}
             and _shape(items[1:], "function_declarator", "compound_statement"), "unsupported function shape")
    signature = parts(items[1])
    _require(_shape(signature, "identifier", "parameter_list")
             and re.fullmatch(rb"[A-Za-z][A-Za-z0-9_]{0,62}", signature[0].text),
             "unsupported declarator")
    params = parts(signature[1])[1:-1]
    _require(not params or _shape(params, "parameter_declaration") and params[0].text == b"void",
             "expected a parameterless function")
    body = parts(items[2])
    bare = items[0].text == b"void"
    _require((bare or items[0].text in _TYPES) and _shape(
        body, "{", "expression_statement" if bare else "return_statement", "}"),
        "expected a single length return or standalone literal")
    statement = parts(body[1])
    _require(len(statement) == (2 if bare else 3) and statement[-2] == node,
             "select the entire length expression or standalone literal")
    return lang, bare


def _inner(node):
    for _ in range(13):
        if node.type != "parenthesized_expression":
            return node
        tokens = parts(node)
        _require(len(tokens) == 3, "unsupported grouping")
        node = tokens[1]
    raise Unresolved(_LIMIT)


def _literal(node, lang):
    """Accumulate actual code units, then validate the complete scalar sequence."""
    _require(node.type == "string_literal", "expected one prefixed text literal")
    raw = node.text
    _require(raw.startswith((b'u8"', b'u"')) and raw.endswith(b'"'), "unsupported text encoding")
    utf8 = raw.startswith(b'u8"')
    width, codec = (1, "utf-8") if utf8 else (2, "utf-16-le")
    body = raw[(3 if utf8 else 2):-1]
    units = bytearray()
    i = 0
    while i < len(body):
        if body[i] in _BASIC:
            units.extend(body[i].to_bytes(width, "little"))
            i += 1
            continue
        escape = body[i:i + 2]
        i += 2
        if escape == b"\\x":
            # Hexadecimal escapes consume *all* following hexadecimal digits.
            digits = _HEX.match(body, i)
            _require(digits and digits.end() - i == 2 * width, "expected an exact-width code unit")
            units.extend(int(digits.group(), 16).to_bytes(width, "little"))
            i = digits.end()
        else:
            _require(lang == "cpp" and escape in {b"\\u", b"\\U"}, "unsupported literal spelling")
            end = i + (4 if escape == b"\\u" else 8)
            _require(end <= len(body) and _HEX.fullmatch(body, i, end), "invalid universal character name")
            scalar = int(body[i:end], 16)
            _require(0xA0 <= scalar <= 0x10FFFF and not 0xD800 <= scalar <= 0xDFFF,
                     "unsupported universal character name")
            units.extend(chr(scalar).encode(codec))
            i = end
    # The internal UTF-16 order is fixed on both encode and decode. It makes
    # no target byte-order assumption and keeps an explicit U+FEFF as data.
    text = units.decode(codec, errors="strict")
    _require(len(text) <= 256, _LIMIT)
    return utf8, text


def _binary(node, op):
    tokens = parts(node)
    _require(node.type == "binary_expression" and len(tokens) == 3 and tokens[1].type == op,
             "unsupported literal array measure")
    return _inner(tokens[0]), _inner(tokens[2])


def _sizeof(node):
    tokens = parts(node)
    _require(node.type == "sizeof_expression", "expected builtin sizeof")
    if _shape(tokens, "sizeof", "(", "type_descriptor", ")"):
        return tokens[2]
    _require(len(tokens) == 2 and tokens[0].type == "sizeof", "unsupported sizeof operand")
    return _inner(tokens[1])


def _divisor(node, lang, utf8):
    target = _sizeof(node)
    if target.type == "type_descriptor":
        _require(lang == "cpp" and target.text == (b"char8_t" if utf8 else b"char16_t"),
                 "unconfirmed literal element type")
        return "sizeof(array) / sizeof(type) - 1"
    _require(target.type == "subscript_expression", "expected the size of a literal element")
    tokens = parts(target)
    if lang == "cpp":
        _require(len(tokens) == 2 and tokens[1].type == "subscript_argument_list",
                 "unsupported subscript expression")
        index = parts(tokens[1])
    else:
        index = tokens[1:]
    _require(_shape(index, "[", "number_literal", "]") and index[1].text == b"0",
             "expected a single initial element")
    element_utf8, _ = _literal(_inner(tokens[0]), lang)
    _require(element_utf8 == utf8, "different literal element types")
    return "sizeof(array) / sizeof(element) - 1"


def _operation(node, lang, bare):
    expression = _inner(node)
    if bare:
        utf8, text = _literal(expression, lang)
        return expression, None, utf8, text
    count, adjustment = _binary(expression, "-")
    _require(adjustment.type == "number_literal" and adjustment.text == b"1",
             "expected removal of one terminating unit")
    if count.type == "binary_expression":
        count, divisor = _binary(count, "/")
    else:
        divisor = None
    literal = _sizeof(count)
    utf8, text = _literal(literal, lang)
    if divisor is None:
        _require(utf8, "element size is implementation-defined")
        operation = "sizeof(array) - 1"
    else:
        operation = _divisor(divisor, lang, utf8)
    return literal, operation, utf8, text


def describe(flow, file: str, node: Node, unit, *, requirement: TextRequirement | None = None) -> dict:
    """Use the existing text-unit contract for a selected, literal-only C/C++ formula."""
    try:
        _require(type(file) is str and len(file) <= 512 and isinstance(node, Node), "expected a text selection")
        lang, bare = _scope(flow.ev, file, node, unit)
        operand, operation, utf8, text = _operation(node, lang, bare)
        counts = {"unicode-scalars": len(text), "utf8-bytes": len(text.encode("utf-8")),
                  "utf16-units": len(text.encode("utf-16-le")) // 2}
        native = None if bare else ("utf8-bytes" if utf8 else "utf16-units")
        standard = _STANDARDS[lang]
        basis = standard + (" UTF-8" if utf8 else " UTF-16") + (" literal" if bare else " code units")
        comparison = _comparison(file, node, native, counts, requirement)
        return dict(kind="text-units", complete=True, status="known", reasons=[],
                    assumptions=[standard, "source as supplied without external preprocessing"],
                    expression=dict(file=file, **position(node)), operand=dict(file=file, **position(operand)),
                    operation=operation, basis=basis, unit=native, count=counts.get(native),
                    counts=counts, comparison=comparison)
    except Unresolved as exc:
        return _unknown(str(exc))
    except (ValueError, OverflowError, RecursionError):
        return _unknown("unsupported text encoding or expression")
