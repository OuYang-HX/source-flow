"""Bounded structural identity of operands of one comparison.

Never infer value equality, purity, a Boolean truth value or SQL nullability.
Group nodes with exactly one child can be removed. Source spelling, including
case, remains significant for identifiers and literals.
"""
from __future__ import annotations

from tree_sitter import Node

from .structure import position

_OPS = {"<", "<=", ">", ">=", "=", "==", "!=", "<>", "===", "!=="}
_EXTRAS = {"comment", "line_comment", "block_comment", "multiline_comment", "marginalia"}
_GROUPS = {"parenthesized_expression"}
_SKIP = {"ERROR", "MISSING", "preproc_if", "preproc_ifdef"}


def _children(node):
    parts = []
    for child in node.children:
        if child.type in _EXTRAS:
            continue
        if child.is_missing or child.type in _SKIP or child.is_extra:
            raise ValueError("uncertain syntax inside comparison")
        parts.append(child)
    return parts


def _shape(root):
    # The stream describes the ordered rooted tree, not a bag of leaf
    # tokens. Preserve arity, punctuation, node types and leaf bytes.
    pending = [(root, 0)]
    while pending:
        node, depth = pending.pop()
        if depth > 48:
            raise ValueError("comparison depth limit exceeded")
        parts = _children(node)
        if (node.type in _GROUPS and len(parts) == 3 and parts[0].type == "("
                and parts[2].type == ")" and parts[1].is_named):
            pending.append((parts[1], depth + 1))
            continue
        yield node.type, len(parts), None if parts else node.text
        pending.extend((child, depth + 1) for child in reversed(parts))


def describe(flow, file, node, unit):
    result = dict(kind="comparison-operands", complete=False, reasons=[], status="unknown",
                  left=None, right=None, operator=None)
    try:
        ev = flow.ev
        if (not isinstance(node, Node) or ev.exact_node(file, *node.byte_range) != node
                or node.has_error or node.type not in {"binary_expression", "comparison_operator"}):
            raise ValueError("expected one binary comparison")
        if node.descendant_count > 512 or node.end_byte-node.start_byte > 8192:
            raise ValueError("comparison size limit exceeded")
        parts = _children(node)
        if len(parts) != 3:
            raise ValueError("expected two operands and one operator")
        left, op, right = parts
        if op.type not in _OPS or (op.type == "=" and unit.lang != "sql"):
            raise ValueError("unsupported comparison operator")
        if not left.is_named or not right.is_named:
            raise ValueError("missing comparison operand")
        if node.type == "binary_expression" and (
                node.child_by_field_name("left") != left or node.child_by_field_name("right") != right):
            raise ValueError("unexpected operand roles")
        same = tuple(_shape(left)) == tuple(_shape(right))
        result.update(complete=True, status="same" if same else "different",
                      operator=op.type, domain="syntax", **position(node),
                      left=dict(file=file, **position(left)), right=dict(file=file, **position(right)))
    except ValueError as exc:
        result["reasons"] = [str(exc)]
    return result
