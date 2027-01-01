"""A positive grammar for the existing Rust statement control-flow graph.

The two event queries share these checks. They do not infer call targets,
model expression evaluation, or build another graph.
"""
from __future__ import annotations

from tree_sitter import Node

from .event_order import _Unknown
from .model import children


_TRANSFERS = {"return_expression", "break_expression", "continue_expression"}
_LOOPS = {"while_expression", "loop_expression", "for_expression"}
_VALUES = {"identifier", "integer_literal", "boolean_literal"}


def _require(value, reason="unsupported Rust event syntax"):
    if not value:
        raise _Unknown(reason)


def _single(node):
    parts = children(node)
    _require(len(parts) == 1)
    return parts[0]


def _field(node, name):
    part = node.child_by_field_name(name)
    _require(part is not None)
    return part


def _plain_name(node):
    _require(node.type == "identifier", "expected a simple Rust identifier")


def _condition(node):
    if node.type == "unary_expression":
        _require(node.child(0).type == "!")
        node = _single(node)
    _plain_name(node)


def _loop(node, defer_rust_conditions):
    parts = children(node)
    body = _field(node, "body")
    if node.type == "while_expression":
        test = _field(node, "condition")
        _require(parts == [test, body])
        if not defer_rust_conditions:
            _condition(test)
    elif node.type == "for_expression":
        pattern, source = _field(node, "pattern"), _field(node, "value")
        _require(parts == [pattern, source, body] and source.type == "range_expression")
        _plain_name(pattern)
        ends = children(source)
        _require(len(ends) == 2 and ends[0].type in {"integer_literal", "identifier"}
                 and ends[1].type == "identifier" and any(c.type == ".." for c in source.children),
                 "expected a simple half-open Rust range")
    else:
        _require(parts == [body], "labeled Rust loop")
    return body


def _value(node, ticket_returns):
    if ticket_returns and node.type == "call_expression":
        _call(node)
    else:
        _require(node.type in _VALUES)


def _let(node, ticket_returns, defer_rust_locals):
    _plain_name(_field(node, "pattern"))
    value = _field(node, "value")
    if not defer_rust_locals:
        _value(value, ticket_returns)
    _require(not node.child_by_field_name("alternative"))
    _require(all(c == value or c.type in _VALUES | {"mutable_specifier", "primitive_type"} for c in children(node)))


def _call(node):
    callee, args = _field(node, "function"), _field(node, "arguments")
    _plain_name(callee)
    _require(children(node) == [callee, args] and args.type == "arguments"
             and all(c.type in _VALUES for c in children(args)), "expected an independent Rust call")


def _return_literal(expr, result):
    """Only an unsuffixed, in-range decimal or a Boolean, never an effect."""
    item = _single(expr)
    if result == b"bool":
        return item.type == "boolean_literal" and item.text in {b"true", b"false"}
    if item.type != "integer_literal" or item.end_byte - item.start_byte > 6 or not item.text.isdigit():
        return False
    return int(item.text) < (1 << (int(result[1:]) - int(result.startswith(b"i"))))


def _statements(body, result=None, *, ticket_returns=False, defer_rust_conditions=False, defer_rust_locals=False):
    # Store the nesting level and whether an unlabeled loop surrounds the
    # statement. Only the guarded model may allow a primitive return literal.
    pending = [(body, 0, False)]
    while pending:
        item, depth, loop = pending.pop()
        _require(depth <= 64, "Rust event nesting limit exceeded")
        if item.type == "if_expression":
            test, yes = _field(item, "condition"), _field(item, "consequence")
            if not defer_rust_conditions:
                _condition(test)
            other = item.child_by_field_name("alternative")
            _require(children(item) == [test, yes] + ([other] if other else []))
            pending.append((yes, depth + 1, loop))
            if other:
                _require(other.type == "else_clause")
                pending.append((_single(other), depth + 1, loop))
            continue
        _require(item.type == "block")
        statements = children(item)
        for index, statement in enumerate(statements):
            if statement.type == "empty_statement":
                continue
            if statement.type == "let_declaration":
                _let(statement, ticket_returns, defer_rust_locals)
                continue
            wrapped = statement.type == "expression_statement"
            expr = _single(statement) if wrapped else statement
            # Unit-valued tail calls and bare transfers can omit the semicolon.
            _require(wrapped or index == len(statements) - 1, "nonterminal Rust expression")
            if expr.type == "call_expression":
                if defer_rust_locals:
                    # The local-store compiler checks argument expressions.
                    _require(wrapped)
                    _plain_name(_field(expr, "function"))
                else:
                    _call(expr)
            elif expr.type == "return_expression" and result is not None:
                _require(_return_literal(expr, result), "expected an in-range Rust return literal")
            elif expr.type in _TRANSFERS:
                _require(not children(expr) and (expr.type == "return_expression" or loop),
                         "expected a bare Rust transfer")
            elif expr.type == "assignment_expression":
                _require(wrapped)
                if not defer_rust_locals:
                    _value(_field(expr, "right"), ticket_returns)
                _plain_name(_field(expr, "left"))
            elif expr.type == "if_expression":
                pending.append((expr, depth + 1, loop))
            elif expr.type in _LOOPS:
                pending.append((_loop(expr, defer_rust_conditions), depth + 1, True))
            else:
                raise _Unknown("unsupported Rust statement or tail expression")


def validate(function: Node, *, literal_returns=False, ticket_returns=False,
             defer_rust_conditions=False, defer_rust_locals=False):
    """Check the whole selected unit before either event contract uses its graph."""
    root = function.parent
    _require(function.type == "function_item" and root and root.type == "source_file"
             and root.named_child_count <= 512, "expected a top-level Rust function")
    previous = function.prev_named_sibling
    while previous and previous.is_extra:
        previous = previous.prev_named_sibling
    _require((previous is None or previous.type != "attribute_item")
             and not any(n.type == "inner_attribute_item" for n in root.named_children),
             "attributed Rust declaration")
    result = function.child_by_field_name("return_type")
    value_type = None
    if literal_returns and result and result.type == "primitive_type":
        value_type = result.text
        _require(value_type in {b"bool", b"i8", b"u8", b"i16", b"u16", b"i32", b"u32", b"i64", b"u64"},
                 "expected a supported fixed-width Rust return type")
    for part in children(function):
        if value_type is not None and part == result:
            continue
        if part.type == "visibility_modifier" and part.text == b"pub":
            continue
        _require(part.type in {"identifier", "parameters", "unit_type", "block"},
                 "expected an ordinary unit-returning Rust function")
    for param in children(_field(function, "parameters")):
        _require(param.type == "parameter" and _field(param, "type").type == "primitive_type"
                 and all(c.type in {"mutable_specifier", "identifier", "primitive_type"} for c in children(param)),
                 "expected a plain Rust scalar parameter")
        _plain_name(_field(param, "pattern"))
    _statements(_field(function, "body"), value_type, ticket_returns=ticket_returns,
                defer_rust_conditions=defer_rust_conditions, defer_rust_locals=defer_rust_locals)


def anchor(node: Node, owner: Node):
    """Authorize only an exact event, including Rust transfer wrapper aliases."""
    if owner.type == "expression_statement":
        expr = _single(owner)
        if expr.type in {"call_expression", "assignment_expression"} and node == owner:
            return
        if expr.type == "call_expression" and node == expr:
            return
    elif owner.type in _TRANSFERS:
        if node == owner or (owner.parent == node and node.type == "expression_statement" and _single(node) == owner):
            return
    elif owner.type in {"let_declaration", "call_expression"} and node == owner:
        return
    raise _Unknown("expected a complete Rust statement, standalone call or bare transfer")
