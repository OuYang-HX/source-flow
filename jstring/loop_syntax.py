"""Recognize a single chain of counted loops and validate lexical bindings."""
from tree_sitter import Node

from .counted_headers import _ECMA, _expect, _identifier, _parts, parse_header
from .decision_errors import Exhausted, Unsupported


def _require(ok):
    if not ok:
        raise Unsupported("unsupported loop syntax or binding")


def _unit(lang, node):
    # Ignore unrelated declarations where bindings are local. C preprocessing
    # and Python range lookup need additional context, so require a standalone
    # unit for these languages.
    root = node
    functions = {"java": "method_declaration", "go": "function_declaration",
                 "rust": "function_item"}
    kind = "function_declaration" if lang in _ECMA else functions.get(lang)
    for _ in range(65):
        if root.type == kind:
            break
        parent = root.parent
        if parent is None:
            _require(kind is None)
            break
        root = parent
    else:
        raise Exhausted("loop ancestor limit")
    if kind is not None:
        owner = root.parent
        if lang == "java":
            _require(owner is not None and owner.type == "class_body" and
                     owner.parent is not None and owner.parent.type == "class_declaration")
        else:
            _require(owner is not None and owner.type in {"source_file", "program"})
    if root.end_byte - root.start_byte > 65536 or root.descendant_count > 2048:
        raise Exhausted("loop unit size limit")
    stack = [(root, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > 64:
            raise Exhausted("loop syntax depth limit")
        stack.extend((child, depth + 1) for child in item.children)
    _require(not root.has_error and b"\\" not in root.text)
    _require(b"??/" not in root.text)  # C line splicing via a trigraph
    return root


def _java_parts(node, *shape):
    if _parts(node)[0].type == "modifiers":
        mods, *rest = _expect(node, "modifiers", *shape)
        tokens = tuple(c.type for c in _parts(mods))
        _require(tokens in {("static",), ("public",), ("private",), ("protected",),
                            ("public", "static"), ("private", "static"), ("protected", "static")})
        return rest
    return _expect(node, *shape)


def _annotation(node, token):
    _, kind = _expect(node, ":", "predefined_type")
    _expect(kind, token)


def _function(lang, root):
    if lang in {"c", "cpp"}:
        fn, = _expect(root, "function_definition")
        ret, decl, body = _expect(fn, "primitive_type", "function_declarator", "compound_statement")
        _require(ret.text == b"void")
        name, params = _expect(decl, "identifier", "parameter_list")
        _, param, _ = _expect(params, "(", "parameter_declaration", ")")
        kind, arg = _expect(param, "primitive_type", "identifier")
        _require(kind.text == b"int")
    elif lang == "java":
        fn = root
        _, name, params, body = _java_parts(fn, "void_type", "identifier", "formal_parameters", "block")
        _, param, _ = _expect(params, "(", "formal_parameter", ")")
        kind, arg = _expect(param, "integral_type", "identifier")
        _expect(kind, "int")
    elif lang in _ECMA:
        fn = root
        head = ("function", "identifier", "formal_parameters")
        if lang != "javascript" and len(_parts(fn)) == 5:
            _, name, params, ret, body = _expect(fn, *head, "type_annotation", "statement_block")
            _annotation(ret, "void")
        else:
            _, name, params, body = _expect(fn, *head, "statement_block")
        if lang == "javascript":
            _, arg, _ = _expect(params, "(", "identifier", ")")
        else:
            _, param, _ = _expect(params, "(", "required_parameter", ")")
            arg, kind = _expect(param, "identifier", "type_annotation")
            _annotation(kind, "number")
    elif lang == "go":
        fn = root
        _, name, params, body = _expect(fn, "func", "identifier", "parameter_list", "block")
        _, param, _ = _expect(params, "(", "parameter_declaration", ")")
        arg, kind = _expect(param, "identifier", "type_identifier")
        _require(kind.text == b"int" and name.text != b"int")
    elif lang == "rust":
        fn = root
        _, name, params, body = _expect(fn, "fn", "identifier", "parameters", "block")
        _, param, _ = _expect(params, "(", "parameter", ")")
        arg, _, kind = _expect(param, "identifier", ":", "primitive_type")
        _require(kind.text == b"i32")
    elif lang == "python":
        fn, = _expect(root, "function_definition")
        if len(_parts(fn)) == 7:
            _, name, params, _, ret, _, body = _expect(
                fn, "def", "identifier", "parameters", "->", "type", ":", "block")
            _expect(ret, "none")
        else:
            _, name, params, _, body = _expect(fn, "def", "identifier", "parameters", ":", "block")
        _, arg, _ = _expect(params, "(", None, ")")
        if arg.type == "typed_parameter":
            arg, _, kind = _expect(arg, "identifier", ":", "type")
            _require(kind.text == b"int")
    else:
        raise Unsupported("unsupported loop language")
    return _identifier(name, lang), _identifier(arg, lang), body


def _statement(lang, block):
    if lang == "python":
        return _expect(block, None)[0]
    if len(_parts(block)) == 2:
        _expect(block, "{", "}")
        return None
    _, item, _ = _expect(block, "{", None, "}")
    if lang == "go" and item.type == "statement_list":
        item, = _expect(item, None)
    if lang == "rust" and item.type == "expression_statement":
        item, = _expect(item, "for_expression")
    return item


def _header(lang, loop):
    if lang == "rust":
        _, var, _, span, body = _expect(loop, "for", "identifier", "in", "range_expression", "block")
        start, op, stop = _expect(span, "integer_literal", None, None)
        _require(start.text == b"0" and op.type in {"..", "..="})
        _require(stop.type in {"identifier", "integer_literal"})
        return var, stop, op.type == "..=", body
    if lang != "python":
        return parse_header(lang, loop)
    _, var, _, call, _, body = _expect(loop, "for", "identifier", "in", "call", ":", "block")
    target, args = _expect(call, "identifier", "argument_list")
    _require(target.text == b"range")
    if len(_parts(args)) == 5:
        _, start, _, stop, _ = _expect(args, "(", "integer", ",", None, ")")
        _require(start.text == b"0")
    else:
        _, stop, _ = _expect(args, "(", None, ")")
    inclusive = stop.type == "binary_operator"
    if inclusive:
        stop, _, one = _expect(stop, None, "+", "integer")
        _require(one.text == b"1")
    _require(stop.type in {"integer", "identifier"})
    return var, stop, inclusive, body


def _copy(lang, stmt):
    expected = {
        "python": "expression_statement", "rust": "let_declaration",
        "go": "short_var_declaration", "java": "local_variable_declaration",
        "c": "declaration", "cpp": "declaration",
    }
    _require(stmt.type == expected.get(lang, "lexical_declaration"))
    if lang == "python":
        assignment, = _expect(stmt, "assignment")
        dest, _, src = _expect(assignment, "identifier", "=", "identifier")
    elif lang == "rust":
        _, dest, _, src, _ = _expect(stmt, "let", "identifier", "=", "identifier", ";")
    elif lang == "go":
        left, _, right = _expect(stmt, "expression_list", ":=", "expression_list")
        dest, = _expect(left, "identifier")
        src, = _expect(right, "identifier")
    else:
        if lang in _ECMA:
            kind, var, _ = _expect(stmt, None, "variable_declarator", ";")
            _require(kind.type in {"let", "const"})
            if lang != "javascript" and len(_parts(var)) == 4:
                dest, annotation, _, src = _expect(var, "identifier", "type_annotation", "=", "identifier")
                _annotation(annotation, "number")
                return dest, src
        elif lang == "java":
            kind, var, _ = _expect(stmt, "integral_type", "variable_declarator", ";")
            _expect(kind, "int")
        else:
            kind, var, _ = _expect(stmt, "primitive_type", "init_declarator", ";")
            _require(kind.text == b"int")
        dest, _, src = _expect(var, "identifier", "=", "identifier")
    return dest, src


def _bound(lang, stop, arg, indices):
    if stop.type == "identifier":
        name = _identifier(stop, lang)
        if name == arg:
            return "input", 0
        _require(name in indices)
        return "index", indices[name]
    digits = stop.text
    _require(len(digits) <= 7 and digits.isdigit() and (digits == b"0" or not digits.startswith(b"0")))
    value = int(digits)
    _require(value <= (32766 if lang in {"c", "cpp"} else 1_000_000))
    return "constant", value


def recognize(lang: str, node: Node, *, locations=None) -> tuple[tuple[str, int, bool], ...]:
    """Return bounds in lexical order for the selected outermost loop."""
    _require(node.type in {"for_statement", "for_expression", "expression_statement"})
    fn, arg, body = _function(lang, _unit(lang, node))
    reserved = {b"range"} if lang == "python" else set()
    _require(fn != arg and not reserved.intersection({fn, arg}))
    reserved.update((fn, arg))
    item = _statement(lang, body)
    if lang == "rust" and node.type == "expression_statement":
        expr, = _expect(node, "for_expression")
        _require(expr.byte_range == node.byte_range)
        node = expr
    _require(item == node)
    bounds = []
    indices = {}
    loop_type = "for_expression" if lang == "rust" else "for_statement"
    while item is not None and item.type == loop_type:
        _require(len(bounds) < 6)
        var, stop, inclusive, body = _header(lang, item)
        name = _identifier(var, lang)
        _require(name not in reserved and name not in indices)
        bounds.append((*_bound(lang, stop, arg, indices), inclusive))
        if locations is not None:
            locations.append((item, var, stop))
        indices[name] = len(bounds) - 1
        item = _statement(lang, body)
    _require(bounds)
    if item is not None and not (lang == "python" and item.type == "pass_statement"):
        dest, src = _copy(lang, item)
        name = _identifier(dest, lang)
        _require(name not in reserved and name not in indices and _identifier(src, lang) in indices)
    return tuple(bounds)
