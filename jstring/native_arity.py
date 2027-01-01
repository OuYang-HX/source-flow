"""Written counts for ordinary C and C++ definitions, independent of applicability."""
from .direct_calls import _require, _scope, parameters
from .model import children

_SCALARS = {b"int", b"char", b"bool", b"_Bool", b"float", b"double", b"short", b"long", b"unsigned"}
_EXPRESSIONS = {"identifier", "number_literal", "true", "false", "parenthesized_expression",
                "binary_expression", "unary_expression", "conditional_expression"}


def _list_shape(node):
    # Some grammars accept a trailing comma. Require exactly one separator
    # between adjacent items and no other punctuation inside the parentheses.
    items = [part for part in node.children if not part.is_extra][1:-1]
    _require(not items or len(items) % 2 and all(
        part.type == "," if i % 2 else part.is_named for i, part in enumerate(items)),
        "unsupported native list separators")


def _signature(method, lang):
    decl = method.child_by_field_name("declarator")
    hint = method.child_by_field_name("type")
    body = method.child_by_field_name("body")
    _require(decl and decl.type == "function_declarator" and hint and hint.text in _SCALARS | {b"void"}
             and body and body.type == "compound_statement"
             and all(item in (decl, hint, body) or item.type == "storage_class_specifier"
                     and item.text == b"static" for item in children(method)),
             "expected a plain native definition")
    name = decl.child_by_field_name("declarator")
    formals = decl.child_by_field_name("parameters")
    _require(name and name.type == "identifier" and name.end_byte - name.start_byte <= 256
             and formals and children(decl) == [name, formals], "expected a direct native declarator")
    _list_shape(formals)
    for param in parameters(method, lang):
        part = param.parent
        kind = part.child_by_field_name("type")
        _require(part.type == "parameter_declaration" and kind and kind.text in _SCALARS
                 and children(part) == [kind, param], "expected scalar value parameters")
    return name, formals


def _body(method, caller):
    # Keep the caller free of nested scopes that can redirect lookup, and
    # exclude calls, writes and indirect expressions from actual operands.
    pending = [method.child_by_field_name("body")]
    while pending:
        item = pending.pop()
        parts = children(item)
        if item.type == "call_expression":
            fn = item.child_by_field_name("function")
            _require(caller and fn and fn.type == "identifier"
                     and item.parent.type in {"expression_statement", "return_statement"},
                     "expected a standalone direct native call")
        elif item.type == "argument_list":
            _list_shape(item)
        elif item.type == "declaration":
            kind = item.child_by_field_name("type")
            _require(kind and kind.text in _SCALARS and len(parts) == 2 and parts[0] == kind
                     and parts[1].type in {"identifier", "init_declarator"}, "unsupported native local")
            parts = parts[1:]
        elif item.type not in {"compound_statement", "expression_statement", "return_statement",
                               "init_declarator"}:
            _require(item.type in _EXPRESSIONS, "unsupported native expression or statement")
        pending.extend(parts)


def declaration(resolver, file, node, root, unit, lang):
    """Use the existing budgeted name lookup without requiring a successful binding."""
    _require(root.descendant_count <= 4096 and root.end_byte <= 262144, "native inspection limit exceeded")
    raw = root.text
    _require(not any(token in raw for token in (b"#", b"%:", b"??", b"\\")),
             "unsupported native preprocessing")
    scope = _scope(node, root, lang)
    _require(scope == unit.node, "unsupported native caller scope")
    methods = children(root)
    _require(all(m.type == "function_definition" for m in methods), "expected only native function definitions")
    source, target = resolver._lookup(file, node, scope, lang)
    _require(source == file and target.parent == root and target.end_byte <= scope.start_byte,
             "expected a preceding native definition")
    name, formals = _signature(target, lang)
    for method in methods:
        if method != target:
            _signature(method, lang)
    _require(lang != "c" or children(formals), "unspecified C parameter list")
    _body(scope, True)
    _body(target, False)
    return target, name, formals
