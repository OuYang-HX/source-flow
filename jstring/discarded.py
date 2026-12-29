"""Prove an ordinary function discards or returns a pure scalar expression.

Use the existing CFG for statement order and exit edges, lexical bindings for
identity, and scalar() for exact evaluation. A closed syntax check covers even
unselected operands. No inference about whether the function is ever called.
"""
from __future__ import annotations

import re

from tree_sitter import Node

from .model import children
from .predicates import parts
from .scalar import scalar
from .structure import position


_LANGS = {"python", "javascript", "typescript", "tsx", "arkts"}
_UNARY = {"unary_expression", "unary_operator", "not_operator"}
_BINARY = {"binary_expression", "binary_operator", "comparison_operator", "boolean_operator"}
_BASE = {"<", "<=", ">", ">=", "==", "!=", "&&", "||", "===", "!=="}
_OPS = {
    "python": {"+", "-", "*", "/", "//", "%", "<", "<=", ">", ">=", "==", "!=", "and", "or"},
    "arkts": {"<", ">", "<=", ">=", "&&", "||"},
}
_BUDGET = "pure expression proof budget exceeded"
_CONTEXT = "expected one ordinary top-level function with no parameters"
_STATEMENT = "unsupported statement or expression position"


class _Unknown(Exception):
    pass


def _require(ok, reason=_STATEMENT):
    if not ok:
        raise _Unknown(reason)


def _shape(node):
    return tuple(n.type for n in parts(node))


def _context(root, unit):
    fn, lang = unit.node, unit.lang
    _require(children(root) == [fn], _CONTEXT)
    if lang == "python":
        _require(fn.type == "function_definition"
                 and _shape(fn) == ("def", "identifier", "parameters", ":", "block"), _CONTEXT)
    else:
        lead = ("function", "identifier", "formal_parameters")
        _require(fn.type == "function_declaration"
                 and _shape(fn) in {lead + ("statement_block",), lead + ("type_annotation", "statement_block")},
                 _CONTEXT)
        annotation = fn.child_by_field_name("return_type")
        if annotation:
            pattern = rb":[ \t]*boolean" if lang == "arkts" else rb":[ \t]*(?:boolean|number)"
            _require(re.fullmatch(pattern, annotation.text), _CONTEXT)
    _require(_shape(fn.child_by_field_name("parameters")) == ("(", ")"), _CONTEXT)
    return fn.child_by_field_name("name"), fn.child_by_field_name("body")


def _syntax(expr, unit, defined):
    # Validate every operand, including short-circuit and conditional arms.
    # scalar() alone can legitimately skip unresolved calls on an untaken arm.
    allowed = _OPS.get(unit.lang, _BASE | {"+", "-", "*", "/", "%"})
    # In the restricted ArkTS subset, both arms must be boolean. Small
    # numbers occur only as direct operands of ordering comparisons.
    todo = [(expr, 0, False)]
    while todo:
        item, depth, numeric = todo.pop()
        _require(depth <= 16, _BUDGET)
        kind = item.type
        if unit.lang == "arkts" and kind != "parenthesized_expression":
            _require(numeric == (kind in {"integer", "number"}), "unsupported ArkTS operand type")
        if kind == "identifier":
            decl = defined.get(item.text)
            _require(decl is not None and unit.bindings.declaration(item) == decl,
                     "unconfirmed scalar binding")
        elif kind in {"true", "false"}:
            continue
        elif kind in {"integer", "number"}:
            _require(re.fullmatch(rb"0|[1-9][0-9]{0,8}", item.text), "expected small decimal integer")
        elif kind == "parenthesized_expression":
            args = children(item)
            _require(len(args) == 1)
            todo.append((args[0], depth + 1, numeric))
        elif kind in _UNARY:
            pair = parts(item)
            _require(len(pair) == 2 and pair[0].type in {"!", "not", "+", "-"})
            _require(unit.lang != "arkts" or pair[0].type == "!")
            todo.append((pair[1], depth + 1, False))
        elif kind in _BINARY:
            terms = parts(item)
            _require(len(terms) == 3 and terms[1].type in allowed, "unsupported scalar operator")
            numeric = terms[1].type in {"<", ">", "<=", ">="}
            todo.extend((term, depth + 1, numeric) for term in terms[::2])
        elif kind in {"conditional_expression", "ternary_expression"}:
            args = children(item)
            _require(len(args) == 3)
            todo.extend((arg, depth + 1, False) for arg in args)
        else:
            raise _Unknown("expression outside pure scalar syntax")


def _binding(stmt, lang):
    if lang == "python":
        if stmt.type != "expression_statement" or len(items := children(stmt)) != 1 or items[0].type != "assignment":
            return None
        terms = parts(items[0])
    else:
        if stmt.type != "lexical_declaration":
            return None
        _require(_shape(stmt) == ("const", "variable_declarator", ";"))
        terms = parts(parts(stmt)[1])
    _require(len(terms) == 3 and terms[0].type == "identifier" and terms[1].type == "=",
             "expected a single direct scalar initializer")
    return terms[0], terms[-1]


def _step(kind, item, unit):
    py = unit.lang == "python"
    suite = "block" if py else "statement_block"
    if kind == "branch":
        statement = item.parent
        _require(statement.type == "if_statement" and statement.parent.type == suite
                 and statement.child_by_field_name("consequence").type == suite)
        return "test", None, item
    _require(item.parent.type == suite)
    if kind == "statement" and (pair := _binding(item, unit.lang)):
        return "binding", *pair
    terms = parts(item)
    if not py:
        _require(terms and terms[-1].type == ";" and terms[-1].text == b";", "expected explicit semicolon")
        terms = terms[:-1]
    if kind == "return":
        _require(item.type == "return_statement" and len(terms) == 2 and terms[0].type == "return")
        return "returned", None, terms[1]
    _require(kind == "statement" and item.type == "expression_statement" and len(terms) == 1)
    return "prior", None, terms[0]


def _steps(unit, layout, body, selected):
    nodes = unit.cfg.block_nodes()
    defined, bindings, actions = {}, {}, {}
    prefix = True
    # Every binding must be a fresh top-level declaration before any use or
    # branch. All later expressions therefore share one immutable environment.
    for i in sorted(range(2, len(nodes)), key=lambda n: nodes[n].start_byte):
        item = nodes[i]
        role, target, expr = _step(layout["blocks"][i]["kind"], item, unit)
        _syntax(expr, unit, defined)
        fact = scalar(expr, unit.lang, bindings=bindings)
        _require(fact.get("complete") is True and fact["kind"] in {"boolean", "integer", "float"},
                 "normal scalar evaluation unproven")
        if unit.lang == "arkts":
            _require(fact["kind"] == "boolean", "expected a closed ArkTS boolean")
        if role == "binding":
            _require(prefix and item.parent == body and len(defined) < 16, "expected a bounded binding prefix")
            key = target.text
            _require(re.fullmatch(rb"[a-zA-Z_][a-zA-Z_0-9]{0,62}", key) and key not in defined
                     and key not in {b"__debug__", b"arguments", b"eval"} and unit.bindings.declaration(target) == target,
                     "ambiguous local declaration")
            defined[key] = target
            bindings[key.decode("ascii")] = fact
        else:
            prefix = False
        direction = "next"
        if role == "test":
            _require(fact["kind"] == "boolean", "unproven control predicate")
            direction = "true" if fact["value"] else "false"
        if i == layout["selectedBlock"]:
            _require(role in {"prior", "returned"} and expr == selected, "select the full statement value")
            if role == "prior":
                _require(unit.lang != "python" or len(children(item.parent)) > 1,
                         "expression is the entire Python suite")
                role = "discarded"
        actions[i] = (role, target or expr, direction)
    return actions


def _path(file, name, layout, actions):
    edges = {}
    for edge in layout["edges"]:
        key = edge["from"], edge["kind"]
        _require(key not in edges, "ambiguous control continuation")
        edges[key] = edge["to"]
    seen = set()
    evidence = [dict(file=file, role="entry", **position(name))]
    block = edges.get((0, "next"))
    while block in actions and block not in seen:
        seen.add(block)
        role, location, edge = actions[block]
        evidence.append(dict(file=file, role=role, **position(location)))
        if block == layout["selectedBlock"]:
            return role, evidence
        if role == "returned":
            break
        block = edges.get((block, edge))
    raise _Unknown("selected statement not reached from function entry")


def describe(flow, file: str, node: Node, unit) -> dict:
    """Select the complete operand of an expression statement or explicit return."""
    try:
        _require(type(file) is str and len(file) <= 512 and isinstance(node, Node)
                 and getattr(unit, "lang", None) in _LANGS, _CONTEXT)
        ev = flow.ev
        root = ev.root_of(file)
        _require(root and not root.has_error and ev.language_of(file) == unit.lang, _CONTEXT)
        source = ev._data[file]
        _require(len(source) <= 8192 and root.descendant_count <= 1024, _BUDGET)
        _require(ev.exact_node(file, *node.byte_range) == node, "selection outside snapshot")
        _require(b"\\" not in source and b"\0" not in source and (unit.lang != "python" or b";" not in source),
                 "unsupported statement spelling")
        name, body = _context(root, unit)
        layout = unit.cfg.describe(node, handles_choices=True)
        _require(layout["complete"] and layout["selectedBlock"] not in {None, 0, 1}
                 and not unit.bindings.issues, "incomplete function control or binding information")
        _require(len(layout["blocks"]) <= 50, _BUDGET)
        actions = _steps(unit, layout, body, node)
        status, evidence = _path(file, name, layout, actions)
        return dict(complete=True, kind="pure-expression", status=status, reasons=[], reachable=True,
                    normal=True, sideEffects=False, assumptions=["ordinary function entry", "standard scalar semantics"],
                    byteOffset=position(node)["byteOffset"], evidence=evidence)
    except _Unknown as exc:
        return dict(complete=False, reasons=[str(exc)], kind="unknown", assumptions=[], evidence=[])
