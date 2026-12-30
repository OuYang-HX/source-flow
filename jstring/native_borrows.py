"""A sufficient, local C++ test for one unresolved call and one argument read."""

import re

from tree_sitter import Node


class _Unsupported(Exception):
    pass


def _require(condition):
    if not condition:
        raise _Unsupported


def _parts(node, kind, *pattern):
    _require(node.type == kind and node.child_count == len(pattern))
    children = node.children
    _require(all(expected is None or child.type == expected
                 for child, expected in zip(children, pattern)))
    return children


def _items(node):
    children = node.children
    _require(2 <= len(children) <= 129 and children[0].type == "(" and children[-1].type == ")")
    _require(len(children) == 2 or len(children) % 2 == 1)
    _require(all(c.type == "," for c in children[2:-1:2]))
    return children[1:-1:2]


def _name(node):
    _require(node.type == "identifier" and re.fullmatch(rb"[A-Za-z][A-Za-z0-9_]*", node.text))
    return node.text


def _signature(owner, unknown):
    tree = owner.parent
    _require(tree and tree.type == "translation_unit" and not tree.has_error
             and tree.descendant_count <= 16384 and tree.end_byte <= 524288
             and tree.named_child_count <= 256)
    source = tree.text
    _require(source and not any(token in source for token in (b"#", b"%:", b"??", b"\\")))
    seen = set()
    owned = None
    for item in tree.named_children:
        if item.type == "comment":
            continue
        if item.type == "declaration":
            result, decl, _ = _parts(item, "declaration", "primitive_type", "function_declarator", ";")
        else:
            result, decl, _ = _parts(item, "function_definition", "primitive_type",
                                     "function_declarator", "compound_statement")
        _require(result.text in {b"void", b"int", b"bool"})
        ident, params = _parts(decl, "function_declarator", "identifier", "parameter_list")
        name = _name(ident)
        _require(name != unknown and name not in seen)
        seen.add(name)
        if item == owner:
            owned = _items(params), name
    _require(owned is not None)
    return owned


def _declare(names, typename, ident):
    name = _name(ident)
    _require(typename.text in {b"int", b"bool"} and name not in names)
    names.add(name)
    return name


def _reads(expr, names, depth=0):
    _require(depth <= 24)
    if expr.type == "identifier":
        name = _name(expr)
        _require(name in names)
        return {name}
    if expr.type in {"true", "false"}:
        return set()
    if expr.type == "number_literal":
        _require(re.fullmatch(rb"0|[1-9][0-9]{0,8}", expr.text))
        return set()
    if expr.type == "parenthesized_expression":
        _, inner, _ = _parts(expr, expr.type, "(", None, ")")
        return _reads(inner, names, depth + 1)
    left, op, right = _parts(expr, "binary_expression", None, None, None)
    _require(op.type in {"+", "-", "*", "==", "!=", "<", "<=", ">", ">="})
    return _reads(left, names, depth + 1) | _reads(right, names, depth + 1)


def _check(unit, call, roots):
    owner = unit.node
    _require(unit.lang == "cpp" and owner.type == "function_definition"
             and owner.descendant_count <= 4096 and isinstance(call, Node)
             and call.type == "call_expression" and isinstance(roots, tuple)
             and 0 < len(roots) <= 64 and all(isinstance(r, Node) for r in roots))
    args = roots[0].parent
    _require(args and args.type == "argument_list" and len(set(roots)) == len(roots))
    read = args.parent
    _require(read and read != call and read.type == "call_expression")
    body = owner.child_by_field_name("body")
    _require(body and all(c.parent and c.parent.parent == body for c in (call, read)))
    unknown, _ = _parts(call, "call_expression", "identifier", "argument_list")
    params, owner_name = _signature(owner, _name(unknown))
    _require(not unit.bindings.issues)
    names = set()
    for param in params:
        typename, ident = _parts(param, "parameter_declaration", "primitive_type", "identifier")
        _declare(names, typename, ident)

    # Only these two calls may observe a local. In particular a third call
    # could retain a reference and use it indirectly at the unknown site.
    pending = {call, read}
    changed = set()
    statements = body.named_children
    _require(len(statements) <= 128)
    for index, stmt in enumerate(statements):
        if stmt.type == "declaration":
            typename, init, _ = _parts(stmt, "declaration", "primitive_type", "init_declarator", ";")
            ident, _, value = _parts(init, "init_declarator", "identifier", "=", None)
            inputs = _reads(value, names)
            name = _declare(names, typename, ident)
            if inputs & changed:
                changed.add(name)
            continue
        if stmt.type == "return_statement":
            _require(index == len(statements) - 1)
            _, expr, _ = _parts(stmt, stmt.type, "return", None, ";")
            if expr.type != "call_expression":
                _reads(expr, names)
                continue
            _require(expr == read)
        else:
            expr, _ = _parts(stmt, "expression_statement", None, ";")
            if expr.type == "assignment_expression":
                ident, _, value = _parts(expr, expr.type, "identifier", "=", None)
                outputs = _reads(ident, names)
                if _reads(value, names) & changed:
                    changed.update(outputs)
                continue

        _require(expr in pending)
        pending.remove(expr)
        fn, operands = _parts(expr, "call_expression", "identifier", "argument_list")
        _require(_name(fn) not in names and fn.text != owner_name
                 and (expr == call or fn.text != unknown.text))
        inputs = {arg: _reads(arg, names) for arg in _items(operands)}
        if expr == call:
            # Overapproximate even rvalues. Never erase a possible write.
            for dependencies in inputs.values():
                changed.update(dependencies)
        else:
            _require(all(root in inputs and not changed.intersection(inputs[root]) for root in roots))
    return not pending


def independent(unit, call: Node, roots: tuple[Node, ...]) -> bool:
    """Check one unresolved direct call against complete arguments of another.

    The caller still checks lookup limits and every other call. False includes
    all unsupported syntax. True concerns only the selected argument reads.
    """
    try:
        return _check(unit, call, roots)
    except _Unsupported:
        return False
