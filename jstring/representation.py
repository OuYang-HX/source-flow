"""Literal radix and exact membership of decimal values in an IEEE format.

This is a fact about a spelling and a format. It neither rounds the value nor
predicts the outcome of compilation, assignment or parsing a runtime string.
"""
from __future__ import annotations

import re
from fractions import Fraction

from tree_sitter import Node

from .structure import enclosing, position


_WEB = {"javascript", "typescript", "tsx", "arkts"}
_C = {"c", "cpp"}
_KINDS = {
    "java": {"decimal_integer_literal", "hex_integer_literal", "octal_integer_literal",
             "binary_integer_literal", "decimal_floating_point_literal"},
    **{lang: {"number"} for lang in _WEB},
    **{lang: {"number_literal"} for lang in _C},
    "go": {"int_literal", "float_literal"}, "rust": {"integer_literal", "float_literal"},
    "python": {"integer"}, "sql": {"literal"},
}
_DIGITS = {2: r"[01]+", 8: r"[0-7]+", 10: r"[0-9]+", 16: r"[0-9a-fA-F]+"}
_DECIMAL = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE]([+-]?[0-9]{1,4}))?")
_C_SUFFIX = re.compile(r"(?:[uU](?:ll|LL|l|L)?|(?:ll|LL|l|L)[uU]?)$")
_RUST_SUFFIX = re.compile(r"_?([ui])(8|16|32|64|128)$")


class _Unknown(Exception):
    pass


def _require(condition, reason="unsupported numeric literal"):
    if not condition:
        raise _Unknown(reason)


def _context(node, lang):
    """Only simple value positions. Exclude type literals, keys and macro tokens."""
    parent = node.parent
    _require(parent and parent.child_count <= 64, "unsupported literal context")
    if lang == "sql":
        _require(parent.type == "term" and parent.children == [node] and parent.parent
                 and parent.parent.type == "select_expression", "expected SQL projection")
    elif lang == "go":
        _require(parent.type == "expression_list" and parent.children == [node] and parent.parent,
                 "expected a single Go initializer")
        owner = parent.parent
        _require(owner.type in {"var_spec", "const_spec", "short_var_declaration", "return_statement"},
                 "unsupported Go literal context")
        return owner
    elif parent.type in {"variable_declarator", "init_declarator", "let_declaration", "const_item", "static_item"}:
        _require(parent.child_by_field_name("value") == node, "expected a literal initializer")
    elif lang == "python" and parent.type == "assignment":
        _require(parent.child_by_field_name("right") == node)
    else:
        _require(parent.type in {"return_statement", "return_expression", "expression_statement"}
                 and parent.named_children == [node], "unsupported literal context")
    return parent


def _declared(flow, file, lang, owner):
    hint = owner.child_by_field_name("type")
    _require(hint and hint.end_byte - hint.start_byte <= 64, "missing numeric declaration")
    if lang == "arkts":
        _require(hint.type == "type_annotation" and hint.named_child_count == 1
                 and hint.named_child(0).type == "predefined_type" and hint.named_child(0).text == b"number",
                 "expected an explicit ArkTS number")
        return 64, hint
    root = flow.ev.root_of(file)
    _require(owner.type in {"var_spec", "const_spec"} and owner.parent
             and owner.parent.parent == root and owner.child_count <= 16
             and len(owner.children_by_field_name("name")) == 1
             and hint.type == "type_identifier" and hint.text in {b"float32", b"float64"},
             "expected package-level Go floating declaration")
    # The last component of an import path need not be the imported package name.
    _require(root.child_count <= 4096 and not any(n.type == "import_declaration" for n in root.named_children),
             "uncertain Go import context")
    flow.resolver.types._go_builtin(file, hint.text.decode())
    return (32 if hint.text == b"float32" else 64), hint


def _digits(raw, lang, radix, prefixed=False):
    if "_" in raw:
        _require(lang not in _C | {"sql"})
        if prefixed and lang in {"python", "rust", "go"}:
            raw = raw.removeprefix("_")
        _require(all(re.fullmatch(_DIGITS[radix], part) for part in raw.split("_")))
        raw = raw.replace("_", "")
    _require(re.fullmatch(_DIGITS[radix], raw), "invalid digits for literal base")
    return int(raw, radix)


def _integer(raw, lang):
    _require(len(raw) <= 128, "integer literal limit exceeded")
    width = 32
    if lang == "java" and raw.endswith(("L", "l")):
        raw, width = raw[:-1], 64
    elif lang in _C:
        raw = _C_SUFFIX.sub("", raw)
    elif lang == "rust":
        # An unsuffixed Rust integer can be inferred as narrowly as i8.
        width = 7
        if suffix := _RUST_SUFFIX.search(raw):
            width = int(suffix[2]) - int(suffix[1] == "i")
            raw = raw[:suffix.start()]
    prefix = raw[:2].lower()
    radix = {"0x": 16, "0b": 2, "0o": 8}.get(prefix)
    if radix:
        _require(lang != "rust" or raw[:2] == prefix)
        if radix == 2:
            _require(lang not in {"c", "sql"})
        if radix == 8:
            _require(lang in _WEB | {"python", "rust", "go"})
        raw = raw[2:]
    elif raw.startswith("0") and (len(raw) > 1 or lang in _C):
        if lang in _C | {"go", "java"}:
            radix = 8
        else:
            _require(lang in {"rust", "sql"} or lang == "python" and not raw.strip("0_"),
                     "ambiguous or unsupported leading zero")
            radix = 10
    else:
        radix = 10
    value = _digits(raw, lang, radix, prefix in {"0x", "0b", "0o"})
    if lang == "java":
        _require(value < (1 << width), "Java literal exceeds its width")
        if value >= (1 << (width - 1)):
            _require(radix != 10, "Java decimal literal requires additional context")
            value -= 1 << width
    elif lang == "rust":
        _require(value < (1 << width), "integer requires a known fitting Rust type")
    _require(abs(value) < 1 << 53, "integer outside exact JSON range")
    return dict(kind="integer", radix=radix, value=value)


def _membership(text, bits):
    match = _DECIMAL.fullmatch(text)
    _require(match and abs(int(match[1] or 0)) <= 1200, "unsupported decimal or exponent limit exceeded")
    # Budget the original bytes and exponent before asking for an exact ratio.
    numerator, denominator = Fraction(text).as_integer_ratio()
    if not numerator:
        return "exact"
    precision, quantum, highest = (24, -149, 127) if bits == 32 else (53, -1074, 1023)
    largest = ((1 << precision) - 1) << (highest - precision + 1)
    if numerator > largest * denominator:
        return "overflow"
    if (numerator << -quantum) < denominator:
        return "belowQuantum"
    if denominator & (denominator - 1):
        return "nonDyadic"
    # The odd part is the shortest significand. A subnormal must also be
    # an integral multiple of the format's smallest positive subnormal.
    significant = numerator // (numerator & -numerator)
    if significant.bit_length() > precision or denominator > 1 << -quantum:
        return "precision"
    return "exact"


def _classify(flow, file, owner, raw, lang, sites):
    bits = None
    if lang == "arkts":
        bits, hint = _declared(flow, file, lang, owner)
        sites.append(("declared", hint))
    prefixed = raw[:2].lower() in {"0x", "0b", "0o"}
    decimal = not prefixed and any(c in raw for c in ".eE")
    if lang == "java" and not prefixed and raw.endswith(("f", "F", "d", "D")):
        decimal, bits = True, 32 if raw[-1].lower() == "f" else 64
        raw = raw[:-1]
    elif lang == "rust" and not prefixed and raw.endswith(("f32", "f64")):
        decimal, bits = True, int(raw[-2:])
        raw = raw[:-3].removesuffix("_")
    if not decimal:
        return _integer(raw, lang)
    if lang == "go":
        bits, hint = _declared(flow, file, lang, owner)
        sites.append(("declared", hint))
    elif bits is None:
        _require(lang in _WEB | {"java", "sql"}, "no definite IEEE format for this literal")
        bits = 64
    if "_" in raw:
        _require(lang != "sql" and not re.search(r"(?<![0-9])_|_(?![0-9])", raw))
        raw = raw.replace("_", "")
    _require(lang not in _WEB or not re.match(r"0[0-9]", raw), "ambiguous decimal leading zero")
    reason = _membership(raw, bits)
    return dict(kind="decimal", format=f"binary{bits}", exact=reason == "exact", reasonCode=reason)


def describe(flow, file: str, node: Node, unit) -> dict:
    """Select one exact literal and report only its radix/value or format membership."""
    try:
        ev, lang = flow.ev, flow.ev.language_of(file)
        _require(isinstance(node, Node) and lang == unit.lang and node.type in _KINDS.get(lang, ())
                 and not node.has_error and node.end_byte - node.start_byte <= 1200,
                 "expected one bounded numeric literal")
        _require(ev.exact_node(file, *node.byte_range) == node and enclosing(node) == unit.node,
                 "literal outside this snapshot")
        owner = _context(node, lang)
        data = ev._data[file]
        _require(not re.match(rb"[A-Za-z0-9_$]", data[node.end_byte:node.end_byte + 1]),
                 "incomplete numeric token")
        sites = [("literal", node)]
        fact = _classify(flow, file, owner, node.text.decode("ascii"), lang, sites)
        evidence = [dict(file=file, role=role, **position(site)) for role, site in sites]
        return dict(complete=True, reasons=[], evidence=evidence, **fact)
    except _Unknown as exc:
        reason = str(exc)
    except (ValueError, OverflowError):
        reason = "unsupported numeric literal or type context"
    return dict(complete=False, kind="unknown", reasons=[reason], evidence=[])
