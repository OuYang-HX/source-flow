"""Bounded, syntax-only measures for selected source units."""
from __future__ import annotations

import re

from tree_sitter import Node

from .control import _CHOICES, _IF, _LOOPS, _NESTED, _loop_parts
from .decision_errors import Exhausted, InvalidInput, Unsupported
from .languages import LANGUAGES
from .review_scope import _FUNCTIONS

_INTEGER = {"integer", "decimal_integer_literal", "integer_literal", "int_literal",
            "number_literal", "number", "literal"}
_BINARY = {"binary_expression", "binary_operator"}
_ARITHMETIC = {b"+", b"-", b"*", b"/", b"%", b"//", b"**"}
_SHORT = {b"&&", b"||", b"and", b"or", b"??"}
# Only these ordinary constructs can surround a decision. In particular a new
# dispatch construct in a grammar must not silently become straight-line code.
_PLAIN = {
    "block", "compound_statement", "statement_block", "constructor_body", "statement_list",
    "else_clause", "condition_clause", "expression_statement", "empty_statement",
    "pass_statement", "return_statement", "return_expression", "break_statement",
    "continue_statement", "break_expression", "continue_expression", "for_clause",
    "range_clause", "parenthesized_expression", "expression_list", "argument_list",
    "arguments", "call", "call_expression", "method_invocation", "field_access",
    "field_expression", "member_expression", "selector_expression", "attribute",
    "subscript", "subscript_expression", "index_expression", "identifier", "this", "self",
    "property_identifier", "field_identifier", "type_identifier", "primitive_type",
    "integral_type", "boolean_type", "floating_point_type", "predefined_type",
    "type_annotation", "type_qualifier", "modifiers", "auto", "placeholder_type_specifier",
    "declaration", "local_variable_declaration", "variable_declaration", "lexical_declaration",
    "let_declaration", "mutable_specifier", "variable_declarator", "init_declarator",
    "var_declaration", "var_spec", "short_var_declaration", "assignment_statement",
    "assignment_expression", "assignment", "augmented_assignment", "augmented_assignment_expression",
    "compound_assignment_expr", "update_expression", "inc_statement", "dec_statement",
    "unary_expression", "unary_operator", "not_operator", "comparison_operator", "boolean_operator",
    "true", "false", "null", "null_literal", "boolean_literal", "none", "nil",
    "float", "float_literal", "decimal_floating_point_literal", "string", "string_literal",
    "string_content", "string_fragment", "string_start", "string_end", "escape_sequence",
    "character_literal", "char_literal", "interpreted_string_literal", "interpreted_string_literal_content",
} | _INTEGER | _BINARY


def _walk(root: Node):
    if root.end_byte - root.start_byte > 65536 or root.descendant_count > 4096:
        raise Exhausted("source complexity size or node limit exceeded")
    if root.has_error:
        raise Unsupported("incomplete syntax")
    stack = [(root, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > 64:
            raise Exhausted("source complexity depth limit exceeded")
        if node.is_missing or node.is_error:
            raise Unsupported("incomplete syntax")
        yield node
        stack.extend((child, depth + 1) for child in node.children)


def _parts(node):
    return [child for child in node.children if not child.is_extra]


def _check_context(node, lang):
    # Macro definitions may be outside the selected expression or function.
    if lang in {"c", "cpp"}:
        root = node
        for _ in range(65):
            if root.parent is None:
                break
            root = root.parent
        else:
            raise Exhausted("source complexity context depth limit exceeded")
        if any(n.type.startswith("preproc_") for n in _walk(root)):
            raise Unsupported("preprocessing outside model")
    for part in _walk(node):
        if part != node and part.type in _NESTED:
            raise Unsupported("nested scope outside model")
        if part.type in {"macro_invocation", "macro_definition", "attribute_item"}:
            raise Unsupported("macro or attribute outside model")


def _volume(node, maximum):
    operators, operands = set(), set()
    ops = args = 0
    pending = [node]
    while pending:
        term = pending.pop()
        parts = _parts(term)
        if term.type == "parenthesized_expression" and len(parts) == 3 and (
                parts[0].type == "(" and parts[2].type == ")"):
            pending.append(parts[1])
        elif term.type in _BINARY and len(parts) == 3 and parts[1].text in _ARITHMETIC:
            ops += 1
            operators.add(parts[1].text)
            pending.extend((parts[0], parts[2]))
        elif term.type == "field" and len(parts) == 1 and parts[0].type == "identifier":
            pending.append(parts[0])
        elif term.type == "identifier" or (
                term.type in _INTEGER and re.fullmatch(rb"[0-9]+", term.text)):
            args += 1
            operands.add(term.text)
        else:
            raise Unsupported("expected scalar arithmetic expression")
    length = ops + args
    vocabulary = len(operators) + len(operands)
    # Both factors are <= 4096, so even the loose bound is 49153 bits.
    over = vocabulary ** length > (1 << maximum)
    return over, dict(operators=ops, operands=args, distinctOperators=len(operators),
                      distinctOperands=len(operands), length=length, vocabulary=vocabulary)


def _searched_case(node):
    parts = _parts(node)
    if (node.type != "case" or len(parts) < 6 or parts[0].type != "keyword_case"
            or parts[-1].type != "keyword_end"):
        raise Unsupported("expected one searched CASE")
    arms = parts[1:-3 if parts[-3].type == "keyword_else" else -1]
    if not arms or len(arms) % 4 or any(
            arms[i].type != "keyword_when" or arms[i + 2].type != "keyword_then"
            for i in range(0, len(arms), 4)):
        raise Unsupported("expected searched CASE arms")
    for part in _walk(node):
        if part == node or part.is_extra or not part.is_named:
            continue
        if not part.child_count and part.text in {
                b"=", b"<", b">", b"<=", b">=", b"!=", b"<>", b"+", b"-", b"*", b"/", b"%"}:
            continue
        if part.type.startswith("keyword_") or part.type in {
                "identifier", "field", "object_reference", "literal", "parenthesized_expression",
                "unary_expression", "binary_expression"}:
            continue
        raise Unsupported("unsupported CASE expression")
    return len(arms) // 4


def _procedure(node, lang):
    body = node.child_by_field_name("body")
    if node.type not in _FUNCTIONS or body is None:
        raise Unsupported("expected one function with body")
    decisions = 0
    for part in _walk(body):
        kind = part.type
        if kind in {"constexpr", "consteval", "async", "await", "?."} or (
                kind == "let_declaration" and any(c.type == "else" for c in part.children)):
            raise Unsupported("conditional or asynchronous construct outside model")
        if part.is_extra or not part.is_named:
            continue
        if kind in _IF or kind in _CHOICES:
            if kind == "conditional_expression" and lang in {"c", "cpp"} and (
                    part.child_by_field_name("consequence") is None):
                raise Unsupported("abbreviated conditional outside model")
            decisions += 1
        elif kind in _LOOPS:
            _, test, _, _, iterable = _loop_parts(part, lang)
            if not iterable and test is None:
                raise Unsupported("expected conditional loop")
            decisions += 1
        elif kind in _BINARY or kind == "boolean_operator":
            parts = _parts(part)
            if len(parts) != 3:
                raise Unsupported("ambiguous operator")
            decisions += int(parts[1].text in _SHORT)
        elif kind == "comparison_operator" and len(_parts(part)) != 3:
            raise Unsupported("chained comparison outside model")
        elif kind in {"augmented_assignment_expression", "assignment_expression"} and any(
                p.type in {"&&=", "||=", "??="} for p in part.children):
            raise Unsupported("conditional assignment outside model")
        elif kind not in _PLAIN:
            raise Unsupported("unsupported procedure construct")
    return decisions


def describe(node: Node, lang: str, *, metric: str, maximum: int) -> dict:
    if type(maximum) is not int or not 0 <= maximum <= 65535 or metric not in (
            "cyclomatic", "halstead-volume"):
        raise InvalidInput("invalid source complexity contract")
    if lang not in LANGUAGES:
        raise Unsupported("unsupported source language")
    _check_context(node, lang)
    assumptions = ["syntax only, no external macros or implicit control effects"]
    if metric == "halstead-volume":
        over, counts = _volume(node, maximum)
        assumptions.append("scalar names and unsigned decimal tokens, grouping excluded")
    else:
        if lang == "sql":
            decisions = _searched_case(node)
            assumptions.append("one choice per WHEN, SQL predicates atomic")
        else:
            decisions = _procedure(node, lang)
            assumptions.append("function body only, ordinary short circuit, calls atomic")
        assumptions.append("one plus written decisions, independent of reachability")
        counts = dict(decisions=decisions, complexity=1 + decisions)
        over = 1 + decisions > maximum
    return dict(kind="source-complexity", complete=True, reasons=[], assumptions=assumptions,
                metric=metric, maximum=maximum, comparison="over-limit" if over else "within-limit",
                **counts)
