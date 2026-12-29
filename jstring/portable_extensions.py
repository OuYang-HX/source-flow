"""Explicit widening of standard C and C++ exact-width integers, if provided."""
from __future__ import annotations

import re

from tree_sitter import Node

from .conversions import _Input, _Type, _points, _require
from .extensions import project
from .model import children
from .predicates import parts
from .structure import enclosing, position


_FIXED = re.compile(rb"(u?)int(8|16|32|64)_t")
_NAME = re.compile(rb"[a-z][a-zA-Z0-9_]{0,62}")
_LIMIT = "exact-width extension budget exceeded"


def _integer(hint, cpp):
    _require(hint and hint.end_byte - hint.start_byte <= 32, "expected an exact-width type")
    raw = hint.text
    if cpp:
        _require(hint.type == "qualified_identifier" and raw.startswith(b"std::"),
                 "expected a qualified standard integer type")
        raw = raw[5:]
    else:
        _require(hint.type in {"primitive_type", "type_identifier"}, "unsupported C integer type")
    match = _FIXED.fullmatch(raw)
    _require(match, "only standard exact widths are supported")
    return _Type(raw.decode(), int(match[2]), not match[1])


def _name(node):
    _require(node.type == "identifier" and _NAME.fullmatch(node.text)
             and node.text not in {b"std", b"main"} and not _FIXED.fullmatch(node.text),
             "uncertain ordinary name or type binding")


def _cast(node, cpp):
    items = parts(node)
    if node.type == "cast_expression":
        _require(len(items) == 4 and items[0].type == "(" and items[2].type == ")",
                 "expected a simple explicit cast")
        descriptor, operand = items[1], items[3]
    else:
        _require(cpp and node.type == "call_expression" and len(items) == 2
                 and items[0].type == "template_function" and items[1].type == "argument_list",
                 "expected an explicit C or C++ integer cast")
        callee, args = parts(items[0]), children(items[1])
        _require(len(callee) == 2 and callee[0].text == b"static_cast"
                 and callee[1].type == "template_argument_list" and len(args) == 1,
                 "expected a single static_cast operand")
        types = children(callee[1])
        _require(len(types) == 1, "expected one static_cast type")
        descriptor, operand = types[0], args[0]
    _require(descriptor.type == "type_descriptor" and len(children(descriptor)) == 1,
             "expected a plain integer target")
    hint = descriptor.child_by_field_name("type")
    target = _integer(hint, cpp)
    for _ in range(8):
        if operand.type != "parenthesized_expression":
            break
        nested = children(operand)
        _require(len(nested) == 1, "unsupported operand grouping")
        operand = nested[0]
    _name(operand)
    return target, hint, operand


def _initializer(node):
    # Decimal unsuffixed magnitudes here fit at least long long. The explicit
    # destination type must itself represent the signed mathematical result.
    _require(node.end_byte - node.start_byte <= 16, _LIMIT)
    if node.type == "unary_expression":
        pair = parts(node)
        _require(len(pair) == 2 and pair[0].type in {"+", "-"} and pair[1].type == "number_literal"
                 and re.fullmatch(rb"0|[1-9][0-9]{0,9}", pair[1].text), "unsupported signed initializer")
        return int(pair[1].text) * (-1 if pair[0].type == "-" else 1)
    _require(node.type == "number_literal" and re.fullmatch(rb"[+-]?(?:0|[1-9][0-9]{0,9})", node.text),
             "expected an ordinary decimal initializer")
    return int(node.text)


def _scope(ev, file, node, unit):
    _require(type(file) is str and len(file) <= 512 and unit and unit.lang in {"c", "cpp"}
             and ev.language_of(file) == unit.lang and len(ev._roots) == 1 and not ev._errors
             and ev.exact_node(file, *node.byte_range) == node and enclosing(node) == unit.node,
             "expected one C or C++ source snapshot")
    root, raw = ev.root_of(file), ev._data[file]
    _require(len(raw) <= 16384 and root.descendant_count <= 2048
             and node.end_byte - node.start_byte <= 256 and node.descendant_count <= 128, _LIMIT)
    _require(raw.count(b"#") == 1 and not any(p in raw for p in (b"%:", b"??", b"\\", b"\0", b"\x1a"))
             and b"\r" not in raw.replace(b"\r\n", b""), "unsupported preprocessing or spelling")
    cpp = unit.lang == "cpp"
    top = children(root)
    header = rb"cstdint" if cpp else rb"stdint\.h"
    _require(len(top) == 2 and top[0].type == "preproc_include"
             and re.fullmatch(rb"#[ \t]*include[ \t]*<" + header + rb">[ \t]*\r?\n", top[0].text)
             and top[1] == unit.node and top[1].type == "function_definition",
             "expected a direct standard header and one standalone function")
    shape = parts(unit.node)
    _require(len(shape) == 3 and shape[1].type == "function_declarator"
             and shape[2].type == "compound_statement", "unsupported function declaration")
    name = parts(shape[1])
    _require(len(name) == 2 and name[1].type == "parameter_list", "unsupported function signature")
    _name(name[0])
    body = parts(shape[2])[1:-1]
    _require(len(body) in {1, 2} and body[-1].type == "return_statement"
             and children(body[-1]) == [node], "expected a single terminal cast")
    return cpp, top[0], _integer(shape[0], cpp), name[1], body


def _conversion(flow, file, node, unit):
    cpp, header, result, params, body = _scope(flow.ev, file, node, unit)
    target, target_hint, operand = _cast(node, cpp)
    _require(target == result, "expected the cast result type as the function result")
    bindings = unit.bindings
    _require(not bindings.issues, "uncertain integer binding")
    decl = bindings.declaration(operand)
    _require(decl and decl.end_byte <= operand.start_byte, "unresolved integer operand")
    initial = None
    if len(body) == 1:
        items = children(params)
        _require(len(items) == 1 and items[0].type == "parameter_declaration"
                 and bindings.unchanged_parameter(operand), "expected one unchanged integer parameter")
        pair = parts(items[0])
        _require(len(pair) == 2 and pair[1] == decl, "expected a plain parameter declaration")
        hint = pair[0]
    else:
        _require(re.fullmatch(rb"\(\s*void\s*\)", params.text) or (cpp and re.fullmatch(rb"\(\s*\)", params.text)),
                 "expected a function without arguments")
        declaration = children(body[0])
        _require(body[0].type == "declaration" and len(declaration) == 2
                 and declaration[1].type == "init_declarator", "expected a single initialized local")
        hint = declaration[0]
        items = parts(declaration[1])
        # This entire function is one literal declaration followed by one
        # returned cast. Check the exact write and read identities, including
        # C++ locals that are mutable in type but never reassigned here.
        _require(len(items) == 3 and items[0] == decl and items[1].type == "="
                 and declaration[1].child_by_field_name("value") == items[2]
                 and list(bindings.references()) == [(decl, "local", (operand,), (decl,))],
                 "unconfirmed initializer")
        initial = items[2]
    source = _integer(hint, cpp)
    _require(source.bits < target.bits, "expected a wider integer target")
    value = (_Input(source, ((source.lower, source.upper),), False) if initial is None
             else _points(source, [_initializer(initial)]))
    # For all wider signed targets the source domain is representable.
    # Wider unsigned targets use modulo arithmetic, even for negative values.
    evidence = [dict(file=file, role=role, **position(site)) for role, site in (
        ("header", header), ("declared", hint), ("binding", decl),
        ("parameter", decl) if initial is None else ("initializer", initial),
        ("target", target_hint), ("operand", operand))]
    return dict(complete=True, source=source.render(), target=target.render(), input=value.render(),
                preservation=value.preservation(target), evidence=evidence)


def describe(flow, file: str, node: Node, unit) -> dict:
    """Specialize the ordinary extensions projection. No native width inference."""
    if not isinstance(node, Node):
        return dict(kind="integer-extension", complete=False, reasons=["expected a cast expression"])
    try:
        conversion = _conversion(flow, file, node, unit)
    except ValueError as exc:
        conversion = dict(complete=False, reasons=[str(exc)])
    fact = project(node, conversion)
    if fact["complete"]:
        basis = "C11 <stdint.h>" if unit.lang == "c" else "C++17 <cstdint>"
        fact["assumptions"] = [basis + " provides the named exact-width integer types",
                               "standard header and no external macros affecting the fragment"]
    return fact


def compare(fact, required):
    """Compare an explicit display mode to an already established extension."""
    if (not isinstance(fact, dict) or required not in ("sign", "zero") or fact.get("complete") is not True
            or fact.get("extension") not in ("sign", "zero")
            or fact.get("sourceHighBit") not in ("none", "some", "all")):
        return "unknown"
    if required == fact["extension"]:
        return "same-mode"
    return {"none": "same-bits", "some": "some-different", "all": "all-different"}[fact["sourceHighBit"]]
