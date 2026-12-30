"""Exact totals on a closed, write-free subset of ordinary functions."""
from __future__ import annotations

import re

from tree_sitter import Node

from .decision_errors import Exhausted, is_strict
from .ecma_links import WRITES
from .model import children
from .predicates import parts
from .structure import position


_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_NAME = re.compile(rb"[A-Za-z_][A-Za-z0-9_]{0,62}")
_LIMIT = "call total budget exceeded"
# Bit i represents entry assignment i. Unused flags merely duplicate rows.
_ALL = 0xffff
_COLUMNS = (0xaaaa, 0xcccc, 0xf0f0, 0xff00)


class Unsupported(ValueError):
    """An expected boundary of the closed fragment."""


def _need(test, reason="unsupported ordinary function"):
    if not test:
        raise Unsupported(reason)


def _budget(ok):
    if not ok:
        raise (Exhausted if is_strict() else Unsupported)(_LIMIT)


def _identifier(node):
    return node.type == "identifier" and _NAME.fullmatch(node.text) and node.text != b"_"


def _context(root, node, lang, *, standard_boolean_header=False):
    # Function-local Bindings cannot see sibling attributes or assignments
    # to external callback names. Admit only simple file-level declarations.
    _budget(root.descendant_count <= 4096 and root.end_byte <= 262144)
    seen = set()
    for item in children(root):
        if lang == "c" and standard_boolean_header and item.type == "preproc_include":
            continue
        if lang == "go" and item.type == "package_clause":
            continue
        if lang in _ECMA and item.type in {"export_statement", "ambient_declaration"}:
            _need(len(children(item)) == 1)
            item = children(item)[0]
        if lang in {"c", "cpp"}:
            _need(item.type in {"function_definition", "declaration"})
            decl = item.child_by_field_name("declarator")
            _need(decl and decl.type == "function_declarator"
                  and len(item.children_by_field_name("declarator")) == 1)
            name = decl.child_by_field_name("declarator")
        else:
            _need(item.type in {"function_declaration", "function_signature", "function_item"})
            name = item.child_by_field_name("name")
        _need(name and _identifier(name) and name.text not in seen, "ambiguous outer declaration")
        seen.add(name.text)
        if lang in _ECMA and item != node:
            stack = [item]
            while stack:
                part = stack.pop()
                _need(part.type not in WRITES, "possible outer binding write")
                stack.extend(children(part))


def _signature(ev, file, node, unit):
    lang = unit.lang
    root = ev.root_of(file)
    _need(root and not root.has_error and ev.language_of(file) == lang and unit.node == node)
    _budget(node.descendant_count <= 2048 and node.end_byte - node.start_byte <= 65536)
    parent = node.parent
    if lang in _ECMA and parent and parent.type == "export_statement":
        parent = parent.parent
    _need(parent == root and ev.exact_node(file, *node.byte_range) == node)
    environment = None
    if lang == "c":
        from .calling_forms import Unsupported as UnsupportedForm, c_environment
        try:
            environment = c_environment(ev._data[file], root)
        except UnsupportedForm as exc:
            raise Unsupported(str(exc)) from exc
    _context(root, node, lang, standard_boolean_header=environment is not None)
    items = parts(node)
    if lang in {"c", "cpp"}:
        if lang == "cpp":
            data = ev._data[file]
            _need(len(data) <= 262144 and not any(s in data for s in (b"#", b"%:", b"??", b"\\", b"\0")),
                  "unsupported preprocessing")
        if items and items[0].text == b"static":
            items = items[1:]
        _need(node.type == "function_definition" and len(items) == 3 and items[0].text == b"void"
              and items[1].type == "function_declarator" and len(parts(items[1])) == 2)
        name, params = parts(items[1])
    else:
        if lang == "rust" and items and items[0].text == b"pub":
            items = items[1:]
        if lang in _ECMA and len(items) == 5 and re.fullmatch(rb":\s*void", items[3].text):
            del items[3]
        _need(len(items) == 4 and node.type == ("function_item" if lang == "rust" else "function_declaration")
              and items[0].type == {"go": "func", "rust": "fn"}.get(lang, "function"))
        name, params = items[1:3]
    _need(_identifier(name) and params.type in {"formal_parameters", "parameter_list", "parameters"}
          and items[-1] == node.child_by_field_name("body"))
    flags, callbacks = set(), set()
    for param in children(params):
        fields = parts(param)
        if lang == "javascript":
            names = [param]
        elif lang in _ECMA:
            _need(param.type == "required_parameter" and len(fields) == 2)
            names = fields[:1]
            if re.fullmatch(rb":\s*\(\s*\)\s*=>\s*void", fields[1].text):
                callbacks.add(names[0])
            else:
                _need(re.fullmatch(rb":\s*boolean", fields[1].text))
        elif lang == "go":
            names = param.children_by_field_name("name")
            _need(names and fields[-1].text == b"bool" and param.type == "parameter_declaration")
        elif lang == "rust":
            _need(len(fields) == 3 and fields[1].type == ":" and fields[2].text == b"bool")
            names = fields[:1]
        else:
            if param.text == b"void" and len(children(params)) == 1:
                continue
            _need(len(fields) == 2 and fields[0].text in {b"bool", b"_Bool"})
            names = fields[1:]
        for ident in names:
            _need(_identifier(ident))
            if ident not in callbacks:
                flags.add(ident)
    _need(not unit.bindings.issues and not unit.bindings.external_writes(), "uncertain local bindings")
    return name, flags, callbacks, environment


def analyze(flow, file, node: Node, unit, sites: tuple[Node, ...]):
    _need(unit and unit.lang in _ECMA | {"go", "rust", "c", "cpp"} and isinstance(node, Node))
    _need(type(sites) is tuple and 1 <= len(sites) <= 16
          and all(isinstance(s, Node) and s.type == "call_expression" for s in sites)
          and len(set(sites)) == len(sites), "expected distinct direct call sites")
    name, flags, callbacks, environment = _signature(flow.ev, file, node, unit)
    bindings = unit.bindings
    pending = set(sites)
    columns = {}
    totals = [0] * 16
    evidence = []
    work = flow.ev.root_of(file).descendant_count

    def record(part, role):
        _budget(len(evidence) < 64)
        evidence.append(dict(position(part), file=file, role=role))

    def condition(expr, depth):
        _budget(depth <= 16)
        tokens = parts(expr)
        if expr.type in {"parenthesized_expression", "condition_clause"} and len(tokens) == 3:
            _need(tokens[0].type == "(" and tokens[-1].type == ")")
            return condition(tokens[1], depth + 1)
        if expr.type == "unary_expression" and len(tokens) == 2 and tokens[0].type == "!":
            return _ALL ^ condition(tokens[1], depth + 1)
        if expr.type == "binary_expression" and len(tokens) == 3 and tokens[1].type in {"&&", "||"}:
            left = condition(tokens[0], depth + 1)
            right = condition(tokens[2], depth + 1)
            return left & right if tokens[1].type == "&&" else left | right
        decl = bindings.declaration(expr)
        _need(_identifier(expr) and decl in flags and decl not in callbacks
              and bindings.unchanged_parameter(expr), "expected an unchanged boolean parameter")
        if decl not in columns:
            _budget(len(columns) < 4)
            columns[decl] = _COLUMNS[len(columns)]
            record(decl, "parameter")
        return columns[decl]

    def call(expr, live):
        tokens = parts(expr)
        _need(len(tokens) == 2 and _identifier(tokens[0]) and tokens[0].text != name.text
              and tokens[0].text not in {b"eval", b"panic", b"recover", b"abort", b"exit", b"longjmp"}
              and tokens[1].type in {"arguments", "argument_list"}, "expected ordinary direct call")
        decl = bindings.declaration(tokens[0])
        if decl is not None:
            if unit.lang == "javascript":
                _need(decl in flags and decl not in columns)
                callbacks.add(decl)
            _need(decl in callbacks and bindings.unchanged_parameter(tokens[0]))
        for arg in children(tokens[1]):
            _need(arg.type in {"number", "number_literal", "int_literal", "integer_literal"}
                  and re.fullmatch(rb"0|[1-9][0-9]{0,3}", arg.text), "unsupported call argument")
        if expr in pending:
            pending.remove(expr)
            record(expr, "call")
            for i in range(16):
                totals[i] += (live >> i) & 1
        else:
            record(expr, "callback")

    def visit(stmt, live, depth):
        # Validate unreachable code too. Only live assignments contribute.
        nonlocal work
        work += 16
        _budget(depth <= 16 and work <= 4096)
        if stmt.type in {"block", "compound_statement", "statement_block", "statement_list"}:
            for child in children(stmt):
                live = visit(child, live, depth + (child.type != "statement_list"))
            return live
        if stmt.type == "expression_statement":
            operands = children(stmt)
            _need(len(operands) == 1)
            stmt = operands[0]
        if stmt.type == "call_expression":
            call(stmt, live)
            return live
        if stmt.type in {"return_statement", "return_expression"}:
            _need(not children(stmt), "expected bare return")
            record(stmt, "return")
            return 0
        _need(stmt.type in {"if_statement", "if_expression"}, "unsupported statement")
        guard = stmt.child_by_field_name("condition")
        yes = stmt.child_by_field_name("consequence")
        no = stmt.child_by_field_name("alternative")
        _need(guard and yes and children(stmt) == [guard, yes] + ([no] if no else [])
              and not any(t.type == "constexpr" for t in parts(stmt)), "unsupported branch")
        record(guard, "guard")
        mask = condition(guard, depth)
        if no and no.type == "else_clause":
            _need(len(children(no)) == 1)
            no = children(no)[0]
        passed = visit(yes, live & mask, depth + 1)
        failed = live & ~mask
        return passed | (visit(no, failed, depth + 1) if no else failed)

    visit(bindings.body, _ALL, 0)
    _need(not pending, "selected call outside supported statements")
    assumptions = [
        "One invocation of a well-formed function with independent boolean guard parameters.",
        "Stable ordinary function bindings and primitive boolean operators, without macros or rewriting.",
        "All calls return normally without writes, reentry, exceptions or nonlocal control transfer.",
        "Only selected direct source sites count, excluding calls inside callbacks.",
    ]
    if environment:
        assumptions[1] = "Stable ordinary function bindings and primitive Boolean operators."
        assumptions.append(environment)
    return min(totals), max(totals), evidence, assumptions
