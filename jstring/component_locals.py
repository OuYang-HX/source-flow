"""Recognize one straight-line scalar binding per statement in a direct helper."""
from .decision_errors import Exhausted, Unsupported
from .name_checks import _ECMA, _TS, _check, _name
from .model import children
from .scalar import _parts as parts
from .ticket_returns import _binding, _number, _one, _return_expression, _signature

_SHAPE = "expected a simple scalar initializer before the return"
_NOTE = "same-file single-return helpers with single-assignment scalar locals only"


def _assignment(node, lang):
    tokens = parts(node)
    if lang in _TS and len(tokens) == 4:
        _check(_number(tokens[1]), _SHAPE)
        del tokens[1]
    _check(len(tokens) == 3 and tokens[1].type == "=", _SHAPE)
    return tokens[0], tokens[2]


def _initializer(stmt, lang):
    if lang == "python":
        _check(stmt.type == "expression_statement", _SHAPE)
        assignment = _one(stmt)
        _check(assignment.type == "assignment", _SHAPE)
        return _assignment(assignment, lang)
    if lang == "go":
        tokens = parts(stmt)
        _check(stmt.type == "short_var_declaration" and len(tokens) == 3
               and tokens[1].type == ":=" and tokens[0].type == tokens[2].type == "expression_list",
               _SHAPE)
        return _one(tokens[0]), _one(tokens[2])
    tokens = parts(stmt)
    if tokens and tokens[-1].type == ";":
        tokens.pop()
    if lang == "rust":
        _check(stmt.type == "let_declaration" and len(tokens) in (4, 6) and tokens[0].type == "let"
               and tokens[-2].type == "=" and (len(tokens) == 4 or
               tokens[2].type == ":" and tokens[3].text == b"i32"), _SHAPE)
        return tokens[1], tokens[-1]
    if lang in _ECMA:
        _check(stmt.type == "lexical_declaration" and len(tokens) == 2
               and tokens[0].type in {"const", "let"} and tokens[1].type == "variable_declarator",
               _SHAPE)
    else:
        if lang == "java":
            _check(stmt.type == "local_variable_declaration", _SHAPE)
            if len(tokens) == 3 and tokens[0].type == "modifiers" and tokens[0].text == b"final":
                tokens = tokens[1:]
            kind = "variable_declarator"
        else:
            _check(lang in {"c", "cpp"} and stmt.type == "declaration", _SHAPE)
            kind = "init_declarator"
        _check(len(tokens) == 2 and tokens[0].text == b"int" and tokens[1].type == kind, _SHAPE)
    return _assignment(tokens[1], lang)


def bindings(query, target, lang):
    body = _signature(target.unit, lang, target.params)
    if lang == "go":
        items = children(body)
        if len(items) == 1 and items[0].type == "statement_list":
            body = items[0]
    statements = children(body)
    if len(statements) > 17:
        raise Exhausted("returned component initializer limit exceeded")
    _check(statements, _SHAPE)
    returned = _return_expression(statements[-1], lang)
    names = {p.text for p in target.params}
    definitions = {}
    query.spend(1 + len(statements))
    for stmt in statements[:-1]:
        decl, value = _initializer(stmt, lang)
        key = _name(decl)
        _binding(key, lang)
        _check(key not in names and decl.type == "identifier", _SHAPE)
        names.add(key)
        definitions[decl] = value
    return returned, definitions


def pending(query):
    # Even an unobserved initializer might have effects. Do not silently
    # discard it. Each invocation must have traversed its entire prefix.
    if query.locals_pending:
        raise Unsupported("unverified initializer in returned component")
