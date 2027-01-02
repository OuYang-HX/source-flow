"""Demand-only Boolean syntax over primitive inputs. No evaluation or call lookup."""

from itertools import islice

from .decision_errors import Exhausted, Unsupported, is_strict

_TS = {"typescript", "tsx", "arkts"}
_ROOT = {
    "java": ("method_declaration", "class_body"),
    "javascript": ("function_declaration", "program"),
    **{lang: ("function_declaration", "program") for lang in _TS},
    "python": ("function_definition", "module"),
    "go": ("function_declaration", "source_file"),
    "rust": ("function_item", "source_file"),
    "c": ("function_definition", "translation_unit"),
    "cpp": ("function_definition", "translation_unit"),
}
_OPS = {b"&&": "and", b"and": "and", b"||": "or", b"or": "or",
        b"==": "eq", b"===": "eq", b"!=": "ne", b"!==": "ne"}


def _require(ok, reason="unsupported boolean declaration"):
    if not ok:
        raise (Unsupported if is_strict() else ValueError)(reason)


def _budget(ok, reason):
    if not ok:
        raise (Exhausted if is_strict() else ValueError)(reason)


def _context(flow, file, fn, lang):
    root = flow.ev.root_of(file)
    _require(lang in _ROOT and flow.ev.language_of(file) == lang and root is not None)
    kind, container = _ROOT[lang]
    parent = fn.parent
    _require(fn.type == kind and parent is not None and parent.type == container)
    _budget(fn.end_byte - fn.start_byte <= 32768 and fn.descendant_count <= 4096,
            "boolean function limit exceeded")
    _require(not fn.has_error, "invalid boolean syntax")
    if lang == "java":
        cls = parent.parent
        _require(cls and cls.type == "class_declaration" and cls.parent == root)
        mods = fn.named_child(0)
        _require(mods.type == "modifiers" and b"static" in mods.text.split()
                 and not mods.named_child_count
                 and not fn.child_by_field_name("dimensions"))
    else:
        _require(parent == root)

    # Bounded file context only for languages with macros or shadowable
    # primitive spellings. Never ask the resolver for a package index.
    if lang in {"go", "rust", "c", "cpp"}:
        _budget(root.end_byte <= 65536 and root.descendant_count <= 32768,
                "uncertain boolean context")
        _require(not root.has_error, "uncertain boolean context")
        if lang in {"c", "cpp"}:
            _require(not any(mark in root.text for mark in (b"#", b"%:", b"??", b"\\"))
                     and all(part.type in {kind, "comment"} for part in root.named_children),
                     "uncertain preprocessing")
        else:
            for part in root.named_children:
                if part.type == kind:
                    name = part.child_by_field_name("name")
                    _require(name and name.text not in {b"bool", b"true", b"false"})
                else:
                    _require(part.type in {"comment", "line_comment", "block_comment", "package_clause"},
                             "uncertain primitive type")


def _parameters(flow, file, fn, lang, condition):
    owner = fn
    types = {b"bool"}
    if lang in {"c", "cpp"}:
        owner = fn.child_by_field_name("declarator")
        _require(owner and owner.type == "function_declarator"
                 and [c.type for c in owner.children] == ["identifier", "parameter_list"])
        if lang == "c":
            types = {t.encode() for t in ("bool", "_Bool") if flow.ev._c_bool_context(file, t)}
        result = fn.child_by_field_name("type")
        _require(result and (result.text in types or (condition and result.text in {b"void", b"int"})))
        _require(all(c.type == "storage_class_specifier" and c.text == b"static"
                     for c in fn.named_children[:-3]))
    else:
        name = fn.child_by_field_name("name")
        _require(name and name.type == "identifier")
        _require(not fn.child_by_field_name("type_parameters"))
        result = fn.child_by_field_name("return_type")
        if lang == "go":
            result = fn.child_by_field_name("result")
        if lang == "java":
            result = fn.child_by_field_name("type")
            _require(result and (result.text == b"boolean" or (condition and result.text in {b"void", b"int"})))
        if not condition and lang in {"rust", "go", "python"}:
            _require((lang == "python" and not result) or (result and result.text == b"bool"))
        if lang == "go" and result:
            _require(result.type == "type_identifier")
        if not condition and lang in _TS and result:
            _require(result.named_child_count == 1 and result.named_child(0).text == b"boolean")
        _require(not any(c.type in {"async", "function_modifiers"} for c in fn.children))
    params = owner.child_by_field_name("parameters")
    _require(params and not any(c.type in {"...", "*", "/"} for c in params.children))
    if lang == "go":
        from .go_parameters import named_groups
        for ids, typ in named_groups(params):
            _require(typ.type == "type_identifier" and typ.text == b"bool")
            yield from ids
        return
    for param in params.named_children:
        kind = param.type
        typ = param.child_by_field_name("type")
        if lang == "java":
            _require(kind == "formal_parameter" and typ and typ.text == b"boolean"
                     and all(c == typ or c.type == "identifier" or
                             (c.type == "modifiers" and c.text == b"final") for c in param.named_children))
            ident = param.child_by_field_name("name")
        elif lang in {"c", "cpp"}:
            _require(kind == "parameter_declaration" and typ and typ.text in types
                     and (param.child_count == 2 or (param.child_count == 3 and param.child(0).text == b"const")))
            ident = param.child_by_field_name("declarator")
        elif lang == "rust":
            _require(kind == "parameter" and typ and typ.text == b"bool" and param.child_count == 3)
            ident = param.child_by_field_name("pattern")
        elif lang in _TS:
            _require(kind == "required_parameter" and param.child_count == 1 + bool(typ)
                     and (not typ or (typ.named_child_count == 1 and typ.named_child(0).text == b"boolean")))
            ident = param.child_by_field_name("pattern")
        elif lang == "python" and kind == "typed_parameter":
            _require(typ and typ.text == b"bool" and param.child_count == 3)
            ident = param.named_child(0)
        else:
            ident = param
        _require(ident and ident.type == "identifier")
        yield ident


def _single(node):
    _require(node.named_child_count == 1, "unsupported boolean syntax")
    return node.named_child(0)


def _selection(fn, selected):
    body = fn.child_by_field_name("body")
    _require(body and body.named_child_count)
    # Hoisted declarations can change even an earlier JavaScript read.
    # Reject writes throughout these small functions, including in branches.
    pending = [body]
    while pending:
        part = pending.pop()
        _require(part.type not in {
            "function_declaration", "generator_function_declaration", "variable_declarator",
            "assignment", "assignment_statement", "assignment_expression", "augmented_assignment",
            "augmented_assignment_expression", "named_expression", "update_expression",
            "short_var_declaration", "let_declaration", "compound_assignment_expr",
            "global_statement", "nonlocal_statement", "yield", "yield_expression",
        }, "uncertain boolean binding")
        pending.extend(part.named_children)
    stmt = body.named_child(0)
    if stmt.type == "statement_list":
        stmt = stmt.named_child(0)
    tail = (fn.type == "function_item" and body.named_child_count == 1 and
            stmt.type in {"identifier", "boolean_literal", "parenthesized_expression",
                          "binary_expression", "unary_expression"})
    if stmt and stmt.type == "expression_statement":
        stmt = _single(stmt)
    _require(tail or stmt and stmt.type in {"return_statement", "return_expression", "if_statement", "if_expression"},
             "unsupported boolean placement")
    condition = stmt.type.startswith("if")
    if tail:
        expr = stmt
    elif not condition:
        expr = _single(stmt)
        if expr.type == "expression_list":
            expr = _single(expr)
    else:
        _require(not stmt.child_by_field_name("initializer"))
        expr = stmt.child_by_field_name("condition")
        _require(expr and expr == stmt.named_child(0))
        if expr.type == "condition_clause":
            _require(expr.child_count == 3)
            if selected == expr:
                return _single(expr), condition
            expr = _single(expr)
    if selected is None:
        # A nested observation derives its own controlling operands below
        # this expression. Other callers still require the entire selection.
        return expr,condition
    while selected != expr and expr.type == "parenthesized_expression":
        expr = _single(expr)
    _require(selected == expr, "incomplete boolean selection")
    return expr, condition


def _validate_names(names, lang):
    _require(isinstance(names, tuple) and 1 <= len(names) <= 16
             and all(isinstance(n, str) and len(n) <= 128 and n.isascii()
                     and n.isidentifier() and n not in {"true", "false", "True", "False"}
                     and not (lang == "go" and n == "_") for n in names)
             and len(set(names)) == len(names), "invalid boolean inputs")


def extract(flow, file, node, unit, names):
    """Use declaration order when names is None. Validate both modes identically."""
    expr,declarations = scope(flow,file,node,unit,names)
    return parse_condition(flow,file,unit.lang,expr,declarations)


def scope(flow,file,node,unit,names):
    fn, lang = unit.node, unit.lang
    _context(flow, file, fn, lang)
    if names is not None:
        _validate_names(names, lang)
    expr, condition = _selection(fn, node)
    params = _parameters(flow, file, fn, lang, condition)
    if names is None:
        declarations = tuple(islice(params, 17))
        _budget(len(declarations) <= 16, "boolean parameter limit exceeded")
        raw = tuple(d.text for d in declarations)
        _require(all(n.isascii() for n in raw), "invalid boolean inputs")
        _validate_names(tuple(n.decode("ascii") for n in raw), lang)
    else:
        declarations = tuple(params)
        raw = tuple(n.encode() for n in names)
        _require(tuple(d.text for d in declarations) == raw, "boolean input mismatch")
    return expr,declarations


def parse_condition(flow,file,lang,expr,declarations):
    """Lower a pure expression after its enclosing bindings have been validated."""
    index = {node.text: i for i, node in enumerate(declarations)}
    uses = []
    remaining = 512

    def parse(part, depth):
        nonlocal remaining
        remaining -= 1
        _budget(depth <= 64 and remaining >= 0, "boolean expression limit exceeded")
        kind = part.type
        if kind == "identifier":
            ordinal = index.get(part.text)
            _require(ordinal is not None, "unknown boolean input")
            uses.append((ordinal, part))
            return ("input", ordinal)
        if kind in {"true", "false", "boolean_literal"}:
            _require(part.text in {b"True", b"False", b"true", b"false"}, "invalid boolean literal")
            if lang == "c":
                _require(flow.ev._c_bool_context(file, part.text.decode()), "uncertain boolean literal")
            return ("constant", part.text in {b"True", b"true"})
        if kind == "parenthesized_expression":
            return parse(_single(part), depth + 1)
        if kind in {"unary_expression", "not_operator"}:
            _require(part.child_count == 2 and part.child(0).text in {b"!", b"not"},
                     "unsupported boolean negation")
            return ("not", parse(_single(part), depth + 1))
        _require(kind in {"binary_expression", "comparison_operator", "boolean_operator"}
                 and part.child_count == 3, "unsupported boolean expression")
        op = _OPS.get(part.child(1).text)
        _require(op, "unsupported boolean operator")
        return (op, parse(part.child(0), depth + 1), parse(part.child(2), depth + 1))

    return parse(expr, 0), declarations, tuple(uses)
