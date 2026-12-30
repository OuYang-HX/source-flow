"""Structural Java copy origins across bounded static calls.

Parameter identities are relative to each method. A return summary can be
shared by two calls, but its formal parameters must be substituted separately
at each site. No equality of runtime values implies equality of source sites.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass

from tree_sitter import Node

from .argument_origins import _FIXED, _check_site, _name, _rhs
from .arguments import _at, _atom, _declared
from .direct_calls import Unresolved, _require, parameters
from .model import children
from .structure import enclosing, position
from .symbols import _modifiers
from .type_facts import _Inference, _PRIMITIVES
from .typed_calls import TypedCalls


_SCALARS = _PRIMITIVES["java"] - {"void"}
_TYPES = {"integral_type", "floating_point_type", "boolean_type"}
_PLAIN = _TYPES | _FIXED | {
    "block", "if_statement", "parenthesized_expression", "ternary_expression",
    "local_variable_declaration", "variable_declarator", "modifiers",
    "return_statement", "expression_statement", "argument_list", "unary_expression",
}


def _field(node, key):
    value = node.child_by_field_name(key)
    _require(value, "missing Java syntax field")
    return value


def _type(query, file, declaration):
    hint = _field(declaration, "type")
    _require(hint.type in _TYPES and not declaration.child_by_field_name("dimensions"),
             "expected an explicit primitive type")
    value = query.declared(file, hint)
    _require(value.token in _SCALARS and value.identity is None and not value.hint,
             "unproven primitive declaration")
    return value.token


def _base(node):
    result = dict(kind="return-origins", scope="java-static", status="unknown", complete=False,
                  origin=None, candidates=[], calls=[], evidence=[], assumptions=[])
    if isinstance(node, Node):
        result.update(position(node))
    return result


class _Cache:
    """Owned by a DataFlow, not by a reusable file-local graph."""

    def __init__(self):
        self.methods = OrderedDict()
        self.reports = OrderedDict()
        self.nodes = self.weight = 0

    def method(self, query, file, unit):
        key = file, unit.node
        if key in self.methods:
            self.methods.move_to_end(key)
            return self.methods[key]
        result = _Method(query, file, unit)
        self.methods[key] = result
        self.nodes += unit.node.descendant_count
        while self.nodes > 16384 or len(self.methods) > 64:
            old = self.methods.popitem(last=False)[1]
            self.nodes -= old.unit.node.descendant_count
        return result

    def save(self, key, value):
        size = 1 + len(value["evidence"]) + len(value["candidates"])
        size += sum(2 + len(c["returns"]) + 2 * len(c["bindings"]) for c in value["calls"])
        self.reports[key] = value, size
        self.weight += size
        while self.weight > 4096 or len(self.reports) > 128:
            self.weight -= self.reports.popitem(last=False)[1][1]


class _Method:
    """A local, source-backed description. Contains no caller-specific values."""

    def __init__(self, query, file, unit):
        method, root = unit.node, query.flow.ev.root_of(file)
        _require(root and not root.has_error and root.descendant_count <= 8192 and root.end_byte <= 262144
                 and type(file) is str and len(file) <= 1024 and unit.lang == "java"
                 and method.type == "method_declaration" and method.descendant_count <= 1024,
                 "unsupported or oversized Java method")
        owner = method.parent.parent
        _require(owner and owner.type == "class_declaration" and owner.parent == root
                 and not any(owner.child_by_field_name(k) for k in ("superclass", "interfaces", "type_parameters"))
                 and all(c.type in {"method_declaration", "constructor_declaration"} for c in children(method.parent)),
                 "expected a plain class without fields, inheritance or initializers")
        mods = _modifiers(method)
        _require("static" in mods and not mods.intersection({"native", "synchronized", "abstract"})
                 and not method.child_by_field_name("type_parameters"), "expected an ordinary static method")
        self.file, self.unit = file, unit
        self.name = _field(method, "name")
        _name(self.name)
        # Keep declaration work independent of which other methods were
        # already cached. A void caller can still read a scalar local.
        types = _Inference(query.flow.resolver.types)
        self.result = "void" if _field(method, "type").type == "void_type" else _type(types, file, method)
        self.params = parameters(method, "java")
        _require(len(self.params) <= 16 and not unit.bindings.issues, "unconfirmed Java parameters")
        self.types = {p: _declared(types, file, p, "java") for p in self.params}
        for decl, *_ in unit.bindings.locals_in_order():
            _name(decl)
            if decl not in self.types:
                parent = decl.parent
                _require(parent.type == "variable_declarator" and not parent.child_by_field_name("dimensions")
                         and parent.parent.type == "local_variable_declaration", "unsupported local storage")
                self.types[decl] = _type(types, file, parent.parent)
        self.reaching = unit.reaching
        _require(not self.reaching.reasons and unit.ir.bindings is unit.bindings
                 and tuple(unit.ir.params) == self.params, "incomplete local reaching definitions")
        self.reads = dict(zip(self.reaching.use_nodes, self.reaching.uses, strict=True))
        _require(len(self.reads) == len(self.reaching.uses), "ambiguous local read")
        self.calls, self.returns = [], []
        self.body = _field(method, "body")
        self._check_body()
        _require(self.result == "void" or 0 < len(self.returns) <= 16, "missing or excessive normal returns")

    def _check_body(self):
        # Permit scalar guard arithmetic. Do not turn that arithmetic into
        # an identity edge when a caller actually asks about its result.
        pending = [self.body]
        bindings = self.unit.bindings
        while pending:
            item = pending.pop()
            kind = item.type
            if kind == "method_invocation":
                receiver = item.child_by_field_name("object")
                if receiver:
                    _require(receiver.type == "identifier" and not bindings.declaration(receiver),
                             "unconfirmed static qualifier")
                    _name(receiver)
                _require(not item.child_by_field_name("type_arguments"), "generic invocation")
                _name(_field(item, "name"))
                self.calls.append(item)
                pending.append(_field(item, "arguments"))
                continue
            if kind == "return_statement":
                result = children(item)
                _require(len(result) == (0 if self.result == "void" else 1), "unexpected return expression")
                self.returns.extend(result)
            elif kind == "identifier":
                _name(item)
                _require(bindings.declaration(item) in self.types, "nonlocal or unbound name")
            elif kind == "assignment_expression":
                target = _field(item, "left")
                _require(item.parent.type == "expression_statement" and target.type == "identifier"
                         and _field(item, "operator").type == "=" and bindings.declaration(target) in self.types,
                         "unsupported write or expression order")
            elif kind == "binary_expression":
                _require(_field(item, "operator").type not in {"/", "%"}, "possibly throwing arithmetic")
            else:
                _require(kind in _PLAIN, "unsupported control, storage or effects")
            pending.extend(reversed(children(item)))


@dataclass(frozen=True, slots=True)
class _Source:
    file: str
    node: Node
    kind: str

    def location(self):
        return dict(kind=self.kind, **_at(self.file, self.node))


class _Query:
    def __init__(self, flow, cache):
        self.flow, self.cache = flow, cache
        self.types = _Inference(flow.resolver.types)
        self.targets, self.heights = {}, {}
        self.active = set()
        self.memo, self.links, self.proof = {}, {}, {}
        self.remaining = 8192
        self.invocations = 0

    def spend(self, amount=1):
        self.remaining -= amount
        _require(self.remaining >= 0, "return origin work limit exceeded")

    def resolve(self, scope, call):
        # TypedCalls checks member access for direct and overloaded edges.
        # Require all Java roots, including for same-owner resolution.
        self.types.owner._java_index()
        return self.flow.resolver.resolve(scope.file, call)

    def walk(self, file, unit, depth=0):
        key = file, unit.node
        _require(depth <= 6 and key not in self.active, "recursive or deep static call")
        if key in self.heights:
            scope, height = self.heights[key]
            _require(height + depth <= 6, "static call depth limit exceeded")
            return scope, height
        self.spend(unit.node.descendant_count)
        scope = self.cache.method(self, file, unit)
        self.active.add(key)
        height = 0
        for call in scope.calls:
            self.invocations += 1
            _require(self.invocations <= 24 and call.descendant_count <= 256,
                     "return origin call limit exceeded")
            target = self.resolve(scope, call)
            callee = self.flow.unit_for(target.unit, "java")
            nested, size = self.walk(target.file, callee, depth + 1)
            _require(target.params == nested.params and len(target.arguments) == len(nested.params),
                     "inconsistent method signature")
            self.targets[call] = nested, target.arguments
            height = max(height, size + 1)
        self.active.remove(key)
        self.heights[key] = scope, height
        return scope, height

    def note(self, scope, node, role):
        self.proof[scope.file, node, role] = None
        _require(len(self.proof) <= 96, "origin evidence limit exceeded")

    @staticmethod
    def merge(found, extra):
        found.update(extra)
        _require(len(found) <= 8, "origin candidate limit exceeded")

    def read(self, scope, atom, token, depth):
        declaration = scope.unit.bindings.declaration(atom)
        kind, use = scope.types.get(declaration), scope.reads.get(atom)
        _require(kind and (token is None or token == kind) and use and not use["mayBeUnassigned"]
                 and 0 < len(use["definitions"]) <= 16, "unproven or converted local read")
        self.note(scope, atom, "read")
        origins = set()
        for i in use["definitions"]:
            entry = scope.reaching.defs[i]
            write = scope.reaching.def_nodes[i]
            _require(entry["reachable"] and scope.unit.bindings.declaration(write) == declaration,
                     "inconsistent reaching declaration")
            if entry["kind"] == "parameter":
                _require(write in scope.params, "unknown entry parameter")
                self.note(scope, write, "parameter")
                origins.add(_Source(scope.file, write, "parameter"))
            else:
                _require(entry["kind"] == "assignment", "unsupported local update")
                value = _rhs(write)
                _require(value and value.end_byte <= atom.start_byte, "cyclic or overlapping definition")
                self.note(scope, write, "write")
                self.merge(origins, self.trace(scope, value, kind, depth + 1))
        return origins

    def invoke(self, caller, call, token, depth):
        _require(call in self.targets, "call outside the checked body")
        callee, arguments = self.targets[call]
        _require(callee.result != "void" and (token is None or token == callee.result), "return conversion")
        self.note(caller, call, "call")
        self.note(callee, callee.name, "callee")
        symbolic = set()
        for value in callee.returns:
            self.note(callee, value, "return")
            self.merge(symbolic, self.trace(callee, value, callee.result, depth + 1))
        # Substitution is by declaration identity and position. Two formals
        # can become a single origin if both are supplied by the same input.
        origins = {s for s in symbolic if s.kind == "literal"}
        formals = {s.node for s in symbolic if s.kind == "parameter"}
        _require(formals.issubset(callee.params), "foreign return parameter")
        bound = []
        for i, param in enumerate(callee.params):
            if param not in formals:
                continue
            argument = arguments[i]
            self.note(caller, argument, "argument")
            self.merge(origins, self.trace(caller, argument, callee.types[param], depth + 1))
            bound.append(dict(index=i, parameter=_at(callee.file, param), argument=_at(caller.file, argument)))
        self.links[call] = dict(site=_at(caller.file, call), target=_at(callee.file, callee.name),
                                returns=[_at(callee.file, v) for v in callee.returns], bindings=bound)
        return origins

    def trace(self, scope, expr, token=None, depth=0):
        self.spend()
        _require(depth <= 24, "copy depth limit exceeded")
        atom = _atom(expr)
        key = atom, token, depth
        if key in self.memo:
            return self.memo[key]
        if atom.type == "identifier":
            found = self.read(scope, atom, token, depth)
        elif atom.type in _FIXED:
            kind = self.types.expr(scope.file, atom).token
            _require(kind in _SCALARS and (not token or token == kind), "literal conversion")
            self.note(scope, atom, "literal")
            found = {_Source(scope.file, atom, "literal")}
        elif atom.type == "method_invocation":
            found = self.invoke(scope, atom, token, depth)
        elif atom.type == "ternary_expression" and token:
            self.note(scope, _field(atom, "condition"), "guard")
            found = set()
            for edge in ("consequence", "alternative"):
                self.merge(found, self.trace(scope, _field(atom, edge), token, depth + 1))
        else:
            raise Unresolved("expected a direct copy, fixed scalar or static return")
        _require(0 < len(found) <= 8, "missing or excessive sources")
        self.memo[key] = frozenset(found)
        return self.memo[key]

    def describe(self, file, node, unit):
        scope, _ = self.walk(file, unit)
        _require(scope.body.start_byte <= node.start_byte and node.end_byte <= scope.body.end_byte,
                 "expected a method body expression")
        _check_site(unit, node)
        origins = self.trace(scope, node)
        keys = sorted(origins, key=lambda s: (s.file, s.node.byte_range, s.kind))
        candidates = [s.location() for s in keys]
        unique = len(keys) == 1
        result = _base(node)
        result.update(complete=unique, status="unique" if unique else "alternatives",
                      origin=keys[0].location() if unique else None, candidates=candidates,
                      reasons=[] if unique else ["multiple structural source identities"],
                      calls=list(self.links.values()),
                      evidence=[dict(role=role, **_at(path, site)) for path, site, role in self.proof],
                      assumptions=["valid Java in the supplied snapshot", "normal evaluation reaches this expression",
                                   "structural branches need not all be feasible"])
        return result


def describe(flow, file: str, node: Node, unit) -> dict:
    """Identify an entry parameter or fixed literal at a Java scalar expression."""
    return deepcopy(_snapshot(flow, file, node, unit))


def _snapshot(flow, file, node, unit):
    """Borrow a report until it is detached at the public query boundary."""
    try:
        _require(type(file) is str and len(file) <= 1024 and isinstance(node, Node)
                 and isinstance(flow.resolver, TypedCalls) and flow.resolver.ev is flow.ev
                 and flow.ev.language_of(file) == "java" and unit and unit.lang == "java"
                 and flow.ev.exact_node(file, *node.byte_range) == node and unit.node == enclosing(node)
                 and node.descendant_count <= 256, "expected a current Java expression")
        cache = getattr(flow, "_return_origin_cache", None)
        if cache is None:
            cache = flow._return_origin_cache = _Cache()
        key = file, node
        if key in cache.reports:
            cache.reports.move_to_end(key)
            return cache.reports[key][0]
        value = _Query(flow, cache).describe(file, node, unit)
        cache.save(key, value)
        return value
    except Unresolved as exc:
        reason = str(exc)
    except (ValueError, OverflowError, RecursionError):
        reason = "unsupported Java return context"
    return dict(_base(node), reasons=[reason])
