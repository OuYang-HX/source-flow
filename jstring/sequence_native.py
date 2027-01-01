"""Lower a narrow sequence of integer array operations without evaluating it."""

from tree_sitter import Node

from .decision_errors import Unsupported


def _require(ok):
    if not ok:
        raise Unsupported("unsupported sequence syntax")


def _parts(node, kind, *pattern):
    children = node.children
    _require(node.type == kind and len(children) == len(pattern))
    for child, expected in zip(children, pattern):
        _require(expected is None or child.type == expected)
    return children


def _number(lang, node):
    kind = {"go": "int_literal", "rust": "integer_literal"}.get(lang, "number_literal")
    _require(node.type == kind and node.text.isdigit())
    return node


def _items(lang, node):
    left, right = ("[", "]") if lang == "rust" else ("{", "}")
    first, *items, last = node.children
    _require(first.type == left and last.type == right and bool(items))
    values = []
    for pos, item in enumerate(items):
        if pos % 2:
            _require(item.type == ",")
        else:
            if lang == "go":
                item, = _parts(item, "literal_element", "int_literal")
            values.append(_number(lang, item))
    return tuple(values)


def _statements(lang, fn):
    if lang in ("c", "cpp"):
        result, decl, body = _parts(fn, "function_definition", "primitive_type",
                                    "function_declarator", "compound_statement")
        _require(result.text == b"int")
        _, params = _parts(decl, "function_declarator", "identifier", "parameter_list")
        if params.child_count == 3:
            _, param, _ = _parts(params, "parameter_list", "(", "parameter_declaration", ")")
            typename, = _parts(param, "parameter_declaration", "primitive_type")
            _require(typename.text == b"void")
        else:
            _parts(params, "parameter_list", "(", ")")
    elif lang == "rust":
        _, _, params, _, result, body = _parts(
            fn, "function_item", "fn", "identifier", "parameters", "->", "primitive_type", "block")
        _parts(params, "parameters", "(", ")")
        _require(result.text == b"i32")
    else:
        _require(lang == "go")
        _, _, params, result, body = _parts(
            fn, "function_declaration", "func", "identifier", "parameter_list", "type_identifier", "block")
        _parts(params, "parameter_list", "(", ")")
        _require(result.text == b"int")
        _, statements, _ = _parts(body, "block", "{", "statement_list", "}")
        return [s for s in statements.children if s.type != ";"]
    first, *statements, last = body.children
    _require(first.type == "{" and last.type == "}")
    return statements


def _native(lang, stmt):
    result, init, _ = _parts(stmt, "declaration", "primitive_type", "init_declarator", ";")
    _require(result.text == b"int")
    decl, _, value = _parts(init, "init_declarator", None, "=", None)
    if decl.type == "pointer_declarator":
        _, name = _parts(decl, "pointer_declarator", "*", "identifier")
        _require(value.type == "identifier")
        return "bind", stmt, name, value, "native"
    _require(value.type == "initializer_list")
    size = None
    if decl.child_count == 4:
        name, _, size, _ = _parts(decl, "array_declarator", "identifier", "[", "number_literal", "]")
        _number(lang, size)
    else:
        name, _, _ = _parts(decl, "array_declarator", "identifier", "[", "]")
    return "new", stmt, name, "native", size, _items(lang, value)


def _single(node):
    value, = _parts(node, "expression_list", None)
    return value


def _go(stmt):
    left, _, right = _parts(stmt, "short_var_declaration", "expression_list", ":=", "expression_list")
    name, value = _single(left), _single(right)
    _require(name.type == "identifier" and name.text != b"_")
    if value.type == "identifier":
        return "bind", stmt, name, value, "infer"
    array, items = _parts(value, "composite_literal", None, "literal_value")
    if array.type == "slice_type":
        _, _, element = _parts(array, "slice_type", "[", "]", "type_identifier")
        storage, size = "shared", None
    else:
        _, size, _, element = _parts(array, "array_type", "[", "int_literal", "]", "type_identifier")
        _number("go", size)
        storage = "value"
    _require(element.text == b"int")
    return "new", stmt, name, storage, size, _items("go", items)


def _rust(stmt, mutable):
    if stmt.child_count == 6:
        _, _, name, _, value, _ = _parts(
            stmt, "let_declaration", "let", "mutable_specifier", "identifier", "=", None, ";")
        mutable.add(name.text)
    else:
        _, name, _, value, _ = _parts(stmt, "let_declaration", "let", "identifier", "=", None, ";")
    if value.type == "identifier":
        return "bind", stmt, name, value, "value"
    _require(value.type == "array_expression")
    return "new", stmt, name, "value", None, _items("rust", value)


def _slot(lang, node):
    if lang == "cpp":
        name, args = _parts(node, "subscript_expression", "identifier", "subscript_argument_list")
        _, index, _ = _parts(args, "subscript_argument_list", "[", None, "]")
    else:
        kind = "subscript_expression" if lang == "c" else "index_expression"
        name, _, index, _ = _parts(node, kind, "identifier", "[", None, "]")
    return name, _number(lang, index)


def _write(lang, stmt, mutable):
    if lang == "go":
        lhs, _, rhs = _parts(stmt, "assignment_statement", "expression_list", "=", "expression_list")
        lhs, rhs = _single(lhs), _single(rhs)
    else:
        expr, _ = _parts(stmt, "expression_statement", "assignment_expression", ";")
        lhs, _, rhs = _parts(expr, "assignment_expression", None, "=", None)
    name, index = _slot(lang, lhs)
    _require(lang != "rust" or name.text in mutable)
    value = (_slot(lang, rhs) if rhs.type in ("index_expression", "subscript_expression")
             else _number(lang, rhs))
    return "write", stmt, name, index, value


def statement(lang, stmt, mutable):
    if lang in ("c", "cpp") and stmt.type == "declaration":
        return _native(lang, stmt)
    if lang == "go" and stmt.type == "short_var_declaration":
        return _go(stmt)
    if lang == "rust" and stmt.type == "let_declaration":
        return _rust(stmt, mutable)
    return _write(lang, stmt, mutable)


def parse(lang: str, function: Node, target: Node, *, expand=None) -> tuple[tuple, ...]:
    """Caller checks context, unique declarations, resolution, sizes and bounds."""
    statements = _statements(lang, function)
    _require(bool(statements))
    last = statements.pop()
    if lang == "go":
        _, result = _parts(last, "return_statement", "return", "expression_list")
        result = _single(result)
    elif lang == "rust":
        expr, _ = _parts(last, "expression_statement", "return_expression", ";")
        _, result = _parts(expr, "return_expression", "return", None)
    else:
        _, result, _ = _parts(last, "return_statement", "return", None, ";")
    _require(result == target)
    mutable = set()

    def lower(stmt):
        return statement(lang, stmt, mutable)

    read = ("read", last, *_slot(lang, result))
    if expand is not None:
        return expand(statements, read, lower)
    return (*(lower(stmt) for stmt in statements), read)
