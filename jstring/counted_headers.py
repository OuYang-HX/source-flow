"""Recognize a narrow counted-loop syntax. Binding and range checks belong to callers."""
from tree_sitter import Node

from .decision_errors import Unsupported


_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_COMMENTS = {"comment", "line_comment", "block_comment"}


def _parts(node):
    return [child for child in node.children if child.type not in _COMMENTS]


def _expect(node, *kinds):
    parts = _parts(node)
    if len(parts) != len(kinds) or any(k is not None and c.type != k for c, k in zip(parts, kinds)):
        raise Unsupported("unsupported counted loop syntax")
    return parts


def _identifier(node, lang):
    name = node.text
    if (node.type != "identifier" or not name or not name.isascii()
            or not name.decode("ascii").isidentifier() or (lang == "go" and name == b"_")):
        raise Unsupported("unsupported loop identifier")
    return name


def _declaration(lang, decl, number):
    if lang == "go":
        left, _, right = _expect(decl, "expression_list", ":=", "expression_list")
        return _expect(left, "identifier")[0], _expect(right, number)[0]

    if lang == "java":
        kind, var, _ = _expect(decl, "integral_type", "variable_declarator", ";")
        _expect(kind, "int")
    elif lang in _ECMA:
        _, var, _ = _expect(decl, "let", "variable_declarator", ";")
        if lang != "javascript" and len(_parts(var)) == 4:
            ident, annotation, _, value = _expect(var, "identifier", "type_annotation", "=", number)
            _, kind = _expect(annotation, ":", "predefined_type")
            _expect(kind, "number")
            return ident, value
    else:
        kind, var, _ = _expect(decl, "primitive_type", "init_declarator", ";")
        if kind.text != b"int":
            raise Unsupported("unsupported loop counter type")
    ident, _, value = _expect(var, "identifier", "=", number)
    return ident, value


def _update(lang, step, number):
    if step.type == "inc_statement" and lang == "go":
        return _expect(step, "identifier", "++")[0]
    if step.type == "update_expression" and lang != "go":
        if _parts(step)[0].type == "++":
            return _expect(step, "++", "identifier")[1]
        return _expect(step, "identifier", "++")[0]
    if lang == "go" and step.type == "assignment_statement":
        left, _, right = _expect(step, "expression_list", "+=", "expression_list")
        ident, = _expect(left, "identifier")
        value, = _expect(right, number)
    elif step.type == ("augmented_assignment_expression" if lang in _ECMA else "assignment_expression"):
        ident, _, value = _expect(step, "identifier", "+=", number)
    else:
        raise Unsupported("unsupported loop update")
    if value.text != b"1":
        raise Unsupported("unsupported loop stride")
    return ident


def parse_header(lang: str, node: Node) -> tuple[Node, Node, bool, Node]:
    """Return the declared identifier, upper bound, inclusivity and braced body."""
    if node.type != "for_statement" or node.has_error:
        raise Unsupported("invalid counted loop")
    if lang == "go":
        _, clause, body = _expect(node, "for", "for_clause", "block")
        decl, _, condition, _, step = _expect(
            clause, "short_var_declaration", ";", "binary_expression", ";", None
        )
        number = "int_literal"
    else:
        if lang == "java":
            init, number, block = "local_variable_declaration", "decimal_integer_literal", "block"
        elif lang in _ECMA:
            init, number, block = "lexical_declaration", "number", "statement_block"
        elif lang in {"c", "cpp"}:
            init, number, block = "declaration", "number_literal", "compound_statement"
        else:
            raise Unsupported("unsupported loop language")
        _, _, decl, condition, _, step, _, body = _expect(
            node, "for", "(", init, "binary_expression", ";", None, ")", block
        )
    if body.child_count < 2 or body.child(0).type != "{" or body.child(body.child_count - 1).type != "}":
        raise Unsupported("unbraced loop body")
    counter, start = _declaration(lang, decl, number)
    name = _identifier(counter, lang)
    if start.text != b"0":
        raise Unsupported("unsupported loop start")
    comparison = _parts(condition)
    if len(comparison) != 3 or comparison[1].type not in {"<", "<="}:
        raise Unsupported("unsupported loop comparison")
    left, op, stop = comparison
    if _identifier(left, lang) != name or _update(lang, step, number).text != name:
        raise Unsupported("inconsistent loop counter")
    if stop.type == "identifier":
        if _identifier(stop, lang) == name:
            raise Unsupported("counter dependent loop bound")
    elif stop.type != number or not stop.text.isdigit() or (len(stop.text) > 1 and stop.text.startswith(b"0")):
        raise Unsupported("unsupported loop bound")
    return counter, stop, op.type == "<=", body
