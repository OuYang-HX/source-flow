"""Explicit role contracts over ordinary positional calls with value copies."""
from __future__ import annotations

import re
from tree_sitter import Node

from .argument_origins import _check_site, _verdict
from .arguments import _at, _atom
from .arity import _target
from .component_locals import _initializer
from .direct_calls import Unresolved, _require, arguments, parameters
from .event_order import _Unknown
from .guarded_events import _TS, _name
from .model import children
from .positional_origins import _Positional
from .structure import enclosing, position
from .ticket_returns import _binding, _number
from .typed_calls import TypedCalls


def _parameters(method, lang):
    names = parameters(method, lang)
    _require(len(names) <= 16, "copy role parameter limit exceeded")
    for ident in names:
        name = _name(ident)
        _binding(name, lang)
        parent = ident.parent
        hint = parent.child_by_field_name("type")
        if lang == "cpp":
            _require(hint and hint.text == b"int" and children(parent) == [hint, ident],
                     "expected by-value int parameters")
        elif lang in _TS:
            _require(_number(hint) and children(parent) == [ident, hint],
                     "expected number parameters")
        elif lang == "python" and parent.type == "typed_parameter":
            _require(hint and hint.text == b"int" and children(parent) == [ident, hint],
                     "expected an unannotated or int parameter")
        else:
            _require(parent == method.child_by_field_name("parameters"), "expected plain parameters")
    return names


def _constant(atom):
    return (atom.type in {"integer", "number", "number_literal"}
            and atom.end_byte - atom.start_byte <= 5 and re.fullmatch(rb"0|[1-9][0-9]*", atom.text)
            and int(atom.text) <= 32767)


class _Copies(_Positional):
    """Reuse role binding, the reaching-definition walk and per-argument evidence."""

    def __init__(self, flow, file, call, unit):
        lang, ev = unit.lang, flow.ev
        root = ev.root_of(file)
        scope = unit.node
        _require(isinstance(flow.resolver, TypedCalls) and ev.language_of(file) == lang
                 and type(file) is str and len(file) <= 1024 and root and not root.has_error
                 and root.descendant_count <= 4096 and root.end_byte <= 262144
                 and isinstance(call, Node) and enclosing(call) == scope and scope.parent == root
                 and ev.exact_node(file, *call.byte_range) == call and call.descendant_count <= 256,
                 "expected one bounded, top-level positional call")
        self.args = arguments(call, lang)
        if lang == "cpp":
            from .native_arity import declaration
            target, self.target, _ = declaration(flow.resolver, file, call, root, unit, lang)
        else:
            target = _target(flow.resolver, file, call, root, unit, lang)
            self.target = target.child_by_field_name("name")
        _binding(_name(self.target), lang)
        _require(target != scope and not unit.bindings.issues, "recursive or ambiguous role context")
        self.caller = _parameters(scope, lang)
        self.params = _parameters(target, lang)
        _require(0 < len(self.params) == len(self.args), "expected matching fixed positional arguments")
        body = scope.child_by_field_name("body")
        statements = children(body)
        _require(1 <= len(statements) <= 33 and statements[-1].type == "expression_statement"
                 and children(statements[-1]) == [call], "expected a terminal standalone call")
        self.unit, self.lang, self.call, self.file = unit, lang, call, file
        self.expected_types = ("scalar",) * len(self.params)
        self.types = dict.fromkeys(self.caller, "scalar")
        seen = {p.text for p in self.caller}
        self.fixed = set()
        for stmt in statements[:-1]:
            decl, expr = _initializer(stmt, lang)
            key = _name(decl)
            _binding(key, lang)
            _require(key not in seen, "ambiguous or repeated local binding")
            atom = _atom(expr)
            if _constant(atom):
                self.fixed.add(atom)
            else:
                _require(atom.type == "identifier" and unit.bindings.declaration(atom) in self.types,
                         "expected a direct copy from an earlier scalar definition")
            seen.add(key)
            self.types[decl] = "scalar"
        for expr in self.args:
            atom = _atom(expr)
            if _constant(atom):
                self.fixed.add(atom)
            else:
                _require(atom.type == "identifier" and unit.bindings.declaration(atom) in self.types,
                         "expected a positional scalar source")
        self.graph = unit.data_slice
        _require(not self.graph.reasons and unit.ir.bindings is unit.bindings
                 and all(decl in unit.ir.slots for decl in self.types), "incomplete scalar write graph")
        _check_site(unit, call)

    def literal(self, atom, token):
        _require(atom in self.fixed, "expected a local small integer site")

    def reference(self, source, token):
        _require(source in self.caller or source in self.fixed, "unrelated role source")


def describe(flow, file, node, unit, *, contract=None):
    result = dict(kind="argument-origins", complete=False, arguments=[], caller=None, target=None,
                  call=None, assumptions=[])
    if isinstance(node, Node) and type(file) is str and len(file) <= 1024:
        result.update(call=_at(file, node), **position(node))
    if contract is not None:
        result["verdict"] = "unknown"
    try:
        call = _Copies(flow, file, node, unit)
        required = call.contract(contract) if contract is not None else None
        rows, actual = call.rows(required)
        reasons = list(dict.fromkeys(r for row in rows for r in row["reasons"]))
        name = unit.node.child_by_field_name("name")
        if unit.lang == "cpp":
            name = unit.node.child_by_field_name("declarator").child_by_field_name("declarator")
        result.update(complete=not reasons, reasons=reasons, arguments=rows,
                      target=_at(file, call.target), caller=_at(file, name),
                      assumptions=["ordinary scalar copies and stable same-file function bindings",
                                   "well-formed functions with normal evaluation"])
        if not reasons and required is not None:
            result["verdict"] = _verdict(actual, required)
    except (Unresolved, _Unknown) as exc:
        result["reasons"] = [str(exc)]
    return result
