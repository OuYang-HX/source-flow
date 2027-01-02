"""Bounded syntax plans for native drawing text, without evaluating expressions.

Assume well-typed sources, no hidden conversions or macros, and a plain receiver
accepting one immutable text argument when its declaration is omitted.
"""
from __future__ import annotations

import re

from tree_sitter import Node

from .decision_errors import Exhausted, Unsupported


_MAX_NODES = 8192
_MAX_BYTES = 256 * 1024
_MAX_PARAMS = 8
_MAX_BINDINGS = 32
_SPLICE = re.compile(rb"(?:\\|\?\?/)[ \t\v\f]*(?:\r|\n)")
_RUST_EXCLUDED = {
    "attribute_item", "inner_attribute_item", "macro_invocation", "macro_definition",
    "generic_function", "generic_type", "type_arguments", "type_parameters",
    "inner_doc_comment_marker", "outer_doc_comment_marker",
}


def _need(ok):
    if not ok:
        raise Unsupported("unsupported native text shape")


def _limit(ok):
    if not ok:
        raise Exhausted("native text plan limit exceeded")


def _parts(node):
    return [c for c in node.children if not c.is_extra]


def _shape(node, *kinds):
    parts = _parts(node)
    _need(len(parts) == len(kinds) and all(k is None or c.type == k for c, k in zip(parts, kinds)))
    return parts


def _identifier(node):
    _need(node.type == "identifier")
    _limit(node.end_byte - node.start_byte <= 128)
    _need(node.text.isascii() and node.text.decode("ascii").isidentifier())
    return node


def _check_file(root, rust):
    _need(isinstance(root, Node) and root.parent is None and not root.has_error)
    _need(root.type == ("source_file" if rust else "translation_unit"))
    _limit(root.descendant_count <= _MAX_NODES and root.end_byte - root.start_byte <= _MAX_BYTES)
    if not rust:
        _need(not _SPLICE.search(root.text))
    pending = [root]
    while pending:
        part = pending.pop()
        _need(not part.type.startswith("preproc_"))
        if rust:
            _need(part.type not in _RUST_EXCLUDED)
        pending.extend(part.children)


def _signature(function, lang):
    if lang == "rust":
        _need(function.type == "function_item")
        _, name, params, body = _shape(function, "fn", "identifier", "parameters", "block")
    else:
        _need(function.type == "function_definition")
        result, head, body = _shape(function, "primitive_type", "function_declarator", "compound_statement")
        _need(result.text == b"void")
        name, params = _shape(head, "identifier", "parameter_list")
    _identifier(name)
    tokens = _parts(params)
    _need(tokens and tokens[0].type == "(" and tokens[-1].type == ")")
    args = tokens[1:-1]
    if lang != "rust" and len(args) == 1 and args[0].text == b"void":
        return name, (), body
    _need(not args or len(args) % 2 == 1 and all(t.type == "," for t in args[1::2]))
    _limit(len(args[::2]) <= _MAX_PARAMS)
    formals = []
    for param in args[::2]:
        if lang == "rust":
            _need(param.type == "parameter")
            identifier, _, kind = _shape(param, "identifier", ":", "primitive_type")
        else:
            _need(param.type == "parameter_declaration")
            kind, identifier = _shape(param, None, "identifier")
            # Some C grammar versions classify _Bool as a type identifier.
            _need(kind.type in {"primitive_type", "type_identifier"})
        _need(kind.text == (b"_Bool" if lang == "c" else b"bool"))
        formals.append(_identifier(identifier))
    return name, tuple(formals), body


def _const_char(qualifier, kind):
    _need(qualifier.type == "type_qualifier" and qualifier.text == b"const"
          and kind.type == "primitive_type" and kind.text == b"char")


def _pointer(pointer):
    _need(pointer.type == "pointer_declarator")
    parts = _parts(pointer)
    _need(len(parts) in (2, 3) and parts[0].type == "*")
    if len(parts) == 3:
        _need(parts[1].type == "type_qualifier" and parts[1].text == b"const")
    return _identifier(parts[-1])


def _prototype(decl, target, width=1):
    _need(decl.type == "declaration")
    result, head, _ = _shape(decl, "primitive_type", "function_declarator", ";")
    _need(result.text == b"void")
    name, params = _shape(head, "identifier", "parameter_list")
    _need(name.text == target.text)
    kinds = ["parameter_declaration", ","] * width
    for param in _shape(params, "(", *kinds[:-1], ")")[1:-1:2]:
        _text_parameter(param)


def _text_parameter(param):
    qualifier, kind, pointer = _shape(param, "type_qualifier", "primitive_type", None)
    _const_char(qualifier, kind)
    if pointer.type == "abstract_pointer_declarator":
        _shape(pointer, "*")
    else:
        _pointer(pointer)


def _binding(decl, rust):
    if rust:
        _need(decl.type == "let_declaration")
        if decl.child_by_field_name("type") is None:
            _, name, _, value, _ = _shape(decl, "let", "identifier", "=", None, ";")
        else:
            _, name, _, ref, _, value, _ = _shape(
                decl, "let", "identifier", ":", "reference_type", "=", None, ";")
            _, kind = _shape(ref, "&", "primitive_type")
            _need(kind.text == b"str")
        return _identifier(name), value
    _need(decl.type == "declaration")
    qualifier, kind, init, _ = _shape(decl, "type_qualifier", "primitive_type", "init_declarator", ";")
    _const_char(qualifier, kind)
    pointer, _, value = _shape(init, "pointer_declarator", "=", None)
    _need(value.type != "initializer_list")
    return _pointer(pointer), value


def plan(root: Node, function: Node, node: Node, lang: str, *, arguments=None):
    """Return ordered boolean names and (text name, initializer) syntax pairs."""
    _need(lang in ("c", "cpp", "rust") and isinstance(function, Node) and isinstance(node, Node))
    rust = lang == "rust"
    _check_file(root, rust)
    items = _parts(root)
    _need(items and items[-1] == function and (len(items) == 1 or not rust and len(items) == 2))
    name, formals, body = _signature(function, lang)
    statements = _parts(body)
    _need(len(statements) >= 3 and statements[0].type == "{" and statements[-1].type == "}")
    declarations = statements[1:-2]
    _limit(len(declarations) <= _MAX_BINDINGS)
    last = statements[-2]
    _need(last.type == "expression_statement")
    call, _ = _shape(last, "call_expression", ";")
    target, args = _shape(call, "identifier", "arguments" if rust else "argument_list")
    _identifier(target)
    _need(target.text != name.text)
    if arguments is None:
        _, argument, _ = _shape(args, "(", None, ")")
        _need(argument == node)
        width = 1
    else:
        width = len(arguments)
        _need(node == call and 2 <= width <= 8)
        actuals = _shape(args, "(", *([None, ","] * width)[:-1], ")")[1:-1:2]
        _need(tuple(actuals) == tuple(arguments))
    if len(items) == 2:
        _prototype(items[0], target, width)
    used = {target.text, name.text}
    for formal in formals:
        _need(formal.text not in used)
        used.add(formal.text)
    bindings = []
    for decl in declarations:
        variable, value = _binding(decl, rust)
        _need(variable.text not in used)
        used.add(variable.text)
        bindings.append((variable, value))
    return formals, tuple(bindings)
