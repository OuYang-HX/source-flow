"""Straight-line syntax accepted by the explicit drawing-handle model."""
from __future__ import annotations

import re

from .argument_sources import _CALL, _LANGUAGES
from .component_locals import _initializer
from .decision_errors import Exhausted
from .direct_calls import arguments, parameters
from .guarded_events import _ECMA, _check, _name
from .model import children
from .predicates import parts
from .structure import function_name
from .ticket_returns import _binding, _one, _return_expression, _signature

_SHAPE = "expected plain by-value scalar bindings in one function scope"
_DECL = {"java": "method_declaration", "python": "function_definition", "rust": "function_item",
         "c": "function_definition", "cpp": "function_definition", "go": "function_declaration",
         **dict.fromkeys(_ECMA, "function_declaration")}


def module(ev, file, lang, owner):
    root = ev.root_of(file)
    _check(root and not root.has_error and len(file) <= 1024 and lang in _LANGUAGES, _SHAPE)
    if root.end_byte > 262144 or root.descendant_count > 8192:
        raise Exhausted("handle module limit exceeded")
    rows = children(root)
    if lang == "java":
        _check(len(rows) == 1 and rows[0].type == "class_declaration"
               and not rows[0].child_by_field_name("superclass"), _SHAPE)
        rows = children(rows[0].child_by_field_name("body"))
    elif lang == "go":
        _check(rows and rows[0].type == "package_clause", _SHAPE)
        rows = rows[1:]
    elif lang in {"c", "cpp"}:
        _check(not any(t in root.text for t in (b"#", b"??", b"%:", b"\\")), _SHAPE)
    _check(owner in rows and all(row.type == _DECL[lang] for row in rows), _SHAPE)
    names = [function_name(fn, lang) for fn in rows]
    _check(all(names) and len(set(names)) == len(rows), "ambiguous handle function")
    return dict(zip(names, rows, strict=True))


def marker_table(ev, file, lang, owner, plans):
    """Keep only verified syntax local to this batch, never the current roles."""
    key = ("marker declarations", file, lang, owner)
    entry = plans.get(key) if plans is not None else None
    if entry is None:
        entry = module(ev, file, lang, owner), set()
        if plans is not None:
            if len(plans) >= 4:
                plans.pop(next(iter(plans)))
            plans[key] = entry
    return entry


def check_marker(decl, lang, acquire, checked):
    key = decl, acquire
    if key not in checked:
        marker(decl, lang, "acquire" if acquire else "statement")
        checked.add(key)


def procedure(fn, lang, value, *, instance=False):
    if fn.descendant_count > 2048:
        raise Exhausted("handle function limit exceeded")
    params = parameters(fn, lang)
    if len(params) > 8:
        raise Exhausted("handle parameter limit exceeded")
    body = _signature(fn, lang, params, procedure=not value, instance=instance)
    rows = children(body)
    if lang == "go" and len(rows) == 1 and rows[0].type == "statement_list":
        rows = children(rows[0])
    if len(rows) > 48:
        raise Exhausted("handle statement limit exceeded")
    returned = None
    if value:
        _check(rows, "expected a returned handle")
        returned = _return_expression(rows.pop(), lang)
    return params, rows, returned


def marker(fn, lang, role):
    params, body, returned = procedure(fn, lang, role == "acquire")
    if lang == "python" and len(body) == 1 and body[0].type == "pass_statement" and returned is None:
        body = []
    _check(len(params) == 1 and not body, "expected a one-parameter marker declaration")
    if returned is not None:
        _check(returned.type == "identifier" and returned.text == params[0].text,
               "expected a simple token placeholder")


def callee(node):
    _check(node.type in _CALL, "expected a direct marker or helper call")
    fn = node.child_by_field_name("function") or node.child_by_field_name("name")
    return fn, _name(fn)


def call(node, lang, *, instance=False):
    fn, name = callee(node)
    prefix = []
    if instance and lang=="java" and (obj := node.child_by_field_name("object")):
        _check(obj.type=="this","expected a current instance call")
        prefix.append(obj)
    _check(children(node) == [*prefix,fn,node.child_by_field_name("arguments")], "indirect handle call")
    return name, arguments(node, lang)


def identifier(node, lang):
    key = _name(node)
    _binding(key, lang)
    return key


def request(node):
    _check(node.type in {"integer", "integer_literal", "int_literal", "decimal_integer_literal",
                         "number", "number_literal"} and node.end_byte - node.start_byte <= 5
           and re.fullmatch(rb"0|[1-9][0-9]*", node.text) and int(node.text) <= 32767,
           "expected a small request number")


def statement(stmt, lang):
    """Return (binding, value or call, mode). New slots have explicit mutability."""
    outer = _one(stmt) if stmt.type == "expression_statement" else stmt
    if outer.type in _CALL:
        return None, outer, "call"
    if lang == "go" and outer.type == "assignment_statement":
        items = parts(outer)
        _check(len(items) == 3 and items[1].type == "=", _SHAPE)
        return _one(items[0]), _one(items[2]), "assign"
    if lang != "python" and outer.type in {"assignment_expression", "assignment"}:
        items = parts(outer)
        _check(len(items) == 3 and items[1].type == "=", _SHAPE)
        return items[0], items[2], "assign"
    if lang == "rust" and stmt.type == "let_declaration":
        tokens = parts(stmt)
        if len(tokens) > 2 and tokens[1].type == "mutable_specifier":
            _check(len(tokens) in (6, 8) and tokens[-1].type == ";" and tokens[-3].type == "="
                   and (len(tokens) == 6 or tokens[3].type == ":" and tokens[4].text == b"i32"), _SHAPE)
            return tokens[2], tokens[-2], "mutable"
    dest, value = _initializer(stmt, lang)
    if lang == "python":
        mode = "bind"
    elif (lang == "rust" or lang in _ECMA and parts(stmt)[0].type == "const"
          or lang == "java" and parts(stmt)[0].type == "modifiers"):
        mode = "fixed"
    else:
        mode = "mutable"
    return dest, value, mode
