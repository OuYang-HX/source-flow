"""Lower a straight-line sequence function. The caller checks budgets and semantics."""
from tree_sitter import Node

from .decision_errors import Unsupported


_TYPED = {"typescript", "tsx", "arkts"}
_ACCESS = {"java": "array_access", "python": "subscript"}
_LITERAL = {"java": "decimal_integer_literal", "python": "integer"}


def _require(ok: bool) -> None:
    if not ok:
        raise Unsupported("unsupported sequence syntax")


def _shape(node: Node, *types: str) -> list[Node]:
    parts = node.children
    _require(len(parts) == len(types) and all(
        kind == "*" or child.type == kind for child, kind in zip(parts, types)
    ))
    return parts


def _annotation(node: Node, array: bool) -> None:
    _, value = _shape(node, ":", "array_type" if array else "predefined_type")
    if array:
        value, _, _ = _shape(value, "predefined_type", "[", "]")
    _shape(value, "number")


def _body(lang: str, fn: Node) -> list[Node]:
    if lang == "python":
        _require(fn.type == "function_definition" and
                 (fn.parent is None or fn.parent.type != "decorated_definition"))
        hint = ("->", "type") if fn.child_count == 7 else ()
        parts = _shape(fn, "def", "identifier", "parameters", *hint, ":", "block")
        if hint:
            name, = _shape(parts[4], "identifier")
            _require(name.text == b"int")
        _shape(parts[2], "(", ")")
        return parts[-1].children
    if lang == "java":
        _require(fn.type == "method_declaration")
        mods = ("modifiers",) if fn.child_count == 5 else ()
        parts = _shape(fn, *mods, "integral_type", "identifier", "formal_parameters", "block")
        if mods:
            _require(tuple(c.type for c in parts[0].children) in {
                ("public",), ("static",), ("public", "static"), ("static", "public"),
            })
        _shape(parts[-4], "int")
        params = parts[-2]
    else:
        _require(lang in _TYPED | {"javascript"} and fn.type == "function_declaration")
        hint = ("type_annotation",) if lang in _TYPED and fn.child_count == 5 else ()
        parts = _shape(fn, "function", "identifier", "formal_parameters", *hint, "statement_block")
        if hint:
            _annotation(parts[3], False)
        params = parts[2]
    _shape(params, "(", ")")
    block = parts[-1].children
    _require(len(block) >= 2 and block[0].type == "{" and block[-1].type == "}")
    return block[1:-1]


def _java_array(base: Node, dims: Node) -> None:
    _shape(base, "int")
    _shape(dims, "[", "]")


def _binding(lang: str, stmt: Node, name: Node, rhs: Node) -> tuple:
    if rhs.type == "identifier":
        return "bind", stmt, name, rhs, "shared"
    if lang == "java":
        if rhs.type == "array_creation_expression":
            _, base, dims, rhs = _shape(rhs, "new", "integral_type", "dimensions", "array_initializer")
            _java_array(base, dims)
        _require(rhs.type == "array_initializer")
        left, right = "{", "}"
    else:
        _require(rhs.type == ("list" if lang == "python" else "array"))
        left, right = "[", "]"
    items = rhs.children
    _require(len(items) >= 3 and len(items) % 2 == 1 and
             items[0].type == left and items[-1].type == right)
    _require(all(c.type == "," for c in items[2:-1:2]))
    values = tuple(items[1:-1:2])
    _require(all(v.type == _LITERAL.get(lang, "number") for v in values))
    return "new", stmt, name, "shared", None, values


def _access(lang: str, node: Node) -> tuple[Node, Node]:
    _require(node.type == _ACCESS.get(lang, "subscript_expression"))
    name, _, index, _ = _shape(node, "identifier", "[", _LITERAL.get(lang, "number"), "]")
    return name, index


def _terminator(lang: str, stmt: Node) -> tuple[str, ...]:
    if lang == "java":
        return (";",)
    if lang != "python" and stmt.child_count and stmt.children[-1].type == ";":
        return (";",)
    return ()


def _statement(lang: str, stmt: Node) -> tuple:
    semi = _terminator(lang, stmt)
    if lang == "java" and stmt.type == "local_variable_declaration":
        array, decl, _ = _shape(stmt, "array_type", "variable_declarator", ";")
        _java_array(*_shape(array, "integral_type", "dimensions"))
        name, _, rhs = _shape(decl, "identifier", "=", "*")
        return _binding(lang, stmt, name, rhs)
    if lang not in {"java", "python"} and stmt.type == "lexical_declaration":
        kind, decl, *_ = _shape(stmt, "*", "variable_declarator", *semi)
        _require(kind.type in {"let", "const"})
        hint = ("type_annotation",) if lang in _TYPED and decl.child_count == 4 else ()
        parts = _shape(decl, "identifier", *hint, "=", "*")
        if hint:
            _annotation(parts[1], True)
        return _binding(lang, stmt, parts[0], parts[-1])
    _require(stmt.type == "expression_statement")
    op = "assignment" if lang == "python" else "assignment_expression"
    assignment = _shape(stmt, op, *semi)[0]
    lhs, _, rhs = _shape(assignment, "*", "=", "*")
    if lang == "python" and lhs.type == "identifier":
        return _binding(lang, stmt, lhs, rhs)
    name, index = _access(lang, lhs)
    value = rhs if rhs.type == _LITERAL.get(lang, "number") else _access(lang, rhs)
    return "write", stmt, name, index, value


def parse(lang: str, function: Node, target: Node, *, expand=None) -> tuple[tuple, ...]:
    """Require the selected access to be the entire final return expression."""
    _require(not function.has_error)
    body = _body(lang, function)
    _require(bool(body) and body[-1].type == "return_statement")
    last = body[-1]
    semi = _terminator(lang, last)
    expr = _shape(last, "return", "*", *semi)[1]
    _require(expr == target)
    read = ("read", last, *_access(lang, expr))
    if expand is not None:
        return expand(body[:-1], read, lambda stmt: _statement(lang, stmt))
    return (*(_statement(lang, stmt) for stmt in body[:-1]), read)
