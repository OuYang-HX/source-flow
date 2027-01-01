"""Follow Java primitive copies back to entry parameters or fixed source sites.

Only an explicit, call-specific contract assigns intended roles. Two literals
with equal values can be different sources. No expression is run.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from tree_sitter import Node

from .arguments import _at, _atom, _declared
from .arity import _target
from .direct_calls import Unresolved, _require, arguments, parameters
from .model import children, text
from .structure import position
from .symbols import _modifiers
from .type_facts import _Inference, _PRIMITIVES
from .typed_calls import TypedCalls


@dataclass(frozen=True, slots=True)
class OriginContract:
    """Target name and all (target parameter name, entry parameter name or literal) anchors."""
    file: str
    call: Node
    target: Node
    pairs: tuple[tuple[Node, Node], ...]


_FIXED = {"decimal_integer_literal", "hex_integer_literal", "octal_integer_literal",
          "binary_integer_literal", "true", "false"}


def _name(node):
    _require(node and node.type == "identifier" and node.end_byte - node.start_byte <= 256
             and text(node) == node.text.decode(), "uncertain Java identifier")
    return text(node)


def _rhs(write):
    """Use the written syntax even when the shared IR has removed wrappers."""
    parent = write.parent
    if parent.type == "variable_declarator" and parent.child_by_field_name("name") == write:
        return parent.child_by_field_name("value")
    _require(parent.type == "assignment_expression" and parent.child_by_field_name("left") == write
             and parent.child_by_field_name("operator").type == "=", "expected a simple copy")
    return parent.child_by_field_name("right")


def _standalone(call, method):
    # Avoid evaluation order and nested statement contexts at the call site.
    for _ in range(8):
        parent = call.parent
        _require(parent and children(parent) == [call], "expected a standalone call")
        if parent.type in {"return_statement", "expression_statement"}:
            _require(parent.parent == method.child_by_field_name("body"), "nested call statement")
            return
        _require(parent.type == "parenthesized_expression", "unsupported call wrapper")
        call = parent
    raise Unresolved("call nesting limit exceeded")


def _check_site(unit, call):
    """A literal argument has no reaching read to establish a live call site."""
    graph = unit.ir
    selected = graph.selected(call)
    _require(not graph.reasons and len(selected) == 1, "incomplete or ambiguous call block")
    block = selected[0]
    live = graph.blocks[block]["reachable"]
    if live is None:
        # A conditional expression can make statement-level labels unknown
        # even when lowering handled all choices. Follow the same finite
        # successor relation as reaching definitions, without guessing values.
        seen, pending = set(), [0]
        while pending:
            here = pending.pop()
            if here == block:
                return
            if here not in seen:
                seen.add(here)
                pending.extend(dst for dst, _ in graph.succ[here])
    _require(live is True, "unreachable call block")


class _Call:
    """One unqualified static call in one class. Reuse lexical bindings and reaching writes."""

    def __init__(self, flow, file, call, unit):
        resolver, ev = flow.resolver, flow.ev
        _require(isinstance(resolver, TypedCalls) and resolver.ev is ev
                 and type(file) is str and len(file) <= 1024 and ev.language_of(file) == "java"
                 and unit and unit.lang == "java" and unit.node.type == "method_declaration"
                 and isinstance(call, Node) and ev.exact_node(file, *call.byte_range) == call,
                 "expected an in-snapshot Java method call")
        root = ev.root_of(file)
        _require(root and ev.files() == (file,) and not root.has_error
                 and root.descendant_count <= 4096 and root.end_byte <= 262144
                 and unit.node.descendant_count <= 2048 and call.descendant_count <= 256,
                 "argument source scope limit exceeded")
        owner = unit.node.parent.parent
        _require(owner and owner.type == "class_declaration" and owner.parent == root
                 and all(item == owner or item.type == "package_declaration" for item in children(root))
                 and not any(owner.child_by_field_name(k) for k in ("superclass", "interfaces", "type_parameters")),
                 "expected a single ordinary Java class")
        _standalone(call, unit.node)
        args = arguments(call, "java")
        _require(0 < len(args) <= 16, "expected one to sixteen positional arguments")
        method = _target(resolver, file, call, root, unit, "java")
        target = resolver.resolve(file, call)
        _require(target.file == file and method == target.unit and method.parent == unit.node.parent
                 and args == target.arguments and parameters(method, "java") == target.params,
                 "ambiguous call target")
        self.file, self.call, self.unit = file, call, unit
        self.target = method.child_by_field_name("name")
        self.params, self.args = target.params, target.arguments
        self.caller = parameters(unit.node, "java")
        _require(len(self.caller) <= 16 and not unit.bindings.issues, "unsupported caller bindings")
        self.reaching = unit.reaching
        _require(not self.reaching.reasons and unit.ir.bindings is unit.bindings,
                 "incomplete reaching definitions")
        _check_site(unit, call)
        self.reads = dict(zip(self.reaching.use_nodes, self.reaching.uses, strict=True))
        _require(len(self.reads) == len(self.reaching.uses), "ambiguous read location")
        self.writes = {name for name, row in zip(self.reaching.def_nodes, self.reaching.defs, strict=True)
                       if row["kind"] == "assignment" and row["reachable"] and name.start_byte < call.start_byte}
        self.query = _Inference(resolver.types)
        self.types = {}
        self.expected_types = tuple(self.storage(param) for param in self.params)
        self.fields = {}
        for member in children(unit.node.parent):
            if member.type == "field_declaration":
                for decl in member.children_by_field_name("declarator"):
                    name = decl.child_by_field_name("name")
                    key = _name(name)
                    _require(key not in self.fields and len(self.fields) < 64, "ambiguous or excessive fields")
                    self.fields[key] = name
            else:
                _require(member.type in {"method_declaration", "constructor_declaration"},
                         "unsupported nested class member")
        for decl, *_ in unit.bindings.locals_in_order():
            _name(decl)

    def storage(self, decl):
        if decl not in self.types:
            if decl in self.params or decl in self.caller:
                token = _declared(self.query, self.file, decl, "java")
            else:
                var = decl.parent
                _require(var.type == "variable_declarator" and not var.child_by_field_name("dimensions"),
                         "expected a primitive declaration")
                if var.parent.type == "field_declaration":
                    _require({"static", "final"} <= _modifiers(var.parent), "unproven fixed field")
                else:
                    _require(var.parent.type == "local_variable_declaration", "unsupported source binding")
                hint = var.parent.child_by_field_name("type")
                _require(hint and hint.type in {"integral_type", "floating_point_type", "boolean_type"},
                         "expected an explicit primitive type")
                token = self.query.declared(self.file, hint).token
                _require(token in _PRIMITIVES["java"] and token != "void", "unsupported storage")
            self.types[decl] = token
        return self.types[decl]

    def literal(self, atom, token):
        _require(atom and atom.type in _FIXED and self.query.expr(self.file, atom).token == token,
                 "expected a fixed source of identical type")

    def reference(self, source, token):
        if source in self.caller:
            _require(self.storage(source) == token, "entry role type mismatch")
            return
        _require(self.query.ev.exact_node(self.file, *source.byte_range) == source,
                 "unrelated fixed source")
        self.literal(source, token)
        outer = source
        for _ in range(8):
            if not outer.parent or outer.parent.type != "parenthesized_expression":
                break
            outer = outer.parent
        if outer in self.args:
            return
        parent = outer.parent
        _require(parent and parent.type in {"variable_declarator", "assignment_expression"},
                 "expected a fixed source at this call or a preceding write")
        write = parent.child_by_field_name("name" if parent.type == "variable_declarator" else "left")
        _require(write and _rhs(write) == outer, "invalid fixed source location")
        if write in self.fields.values():
            decl = write
        else:
            _require(write in self.writes, "unrelated fixed source")
            decl = self.unit.bindings.declaration(write)
        _require(decl and self.storage(decl) == token, "fixed role type mismatch")

    def contract(self, rule):
        _require(type(rule) is OriginContract and type(rule.file) is str and rule.file == self.file
                 and isinstance(rule.call, Node) and rule.call == self.call and isinstance(rule.target, Node)
                 and rule.target == self.target and type(rule.pairs) is tuple
                 and len(rule.pairs) == len(self.params), "invalid or stale argument contract")
        selected = {}
        for pair in rule.pairs:
            _require(type(pair) is tuple and len(pair) == 2 and all(isinstance(n, Node) for n in pair),
                     "invalid role pair")
            param, source = pair
            _require(param in self.params and param not in selected, "invalid target parameter")
            self.reference(source, self.expected_types[self.params.index(param)])
            selected[param] = source
        return tuple(selected[p] for p in self.params)

    def trace(self, expr, token):
        """Every incoming definition must lead to the very same source node."""
        stack = [(expr, 0)]
        visited, found, recorded, path = set(), set(), set(), []

        def note(role, node):
            if (role, node) in recorded:
                return
            _require(len(path) < 64, "argument evidence limit exceeded")
            recorded.add((role, node))
            path.append(dict(role=role, **_at(self.file, node)))

        while stack:
            value, depth = stack.pop()
            _require(value and depth <= 16, "argument copy depth limit exceeded")
            atom = _atom(value)
            if atom in visited:
                continue
            visited.add(atom)
            if atom.type in _FIXED:
                self.literal(atom, token)
                note("fixed", atom)
                found.add(atom)
                continue
            _require(atom.type == "identifier", "expected a direct copy or fixed source")
            key = _name(atom)
            note("read", atom)
            decl = self.unit.bindings.declaration(atom)
            if decl is None:
                field = self.fields.get(key)
                _require(field and self.storage(field) == token, "unknown or converted field")
                initial = _rhs(field)
                _require(initial, "missing field initializer")
                literal = _atom(initial)
                self.literal(literal, token)
                note("field", field)
                note("fixed", literal)
                found.add(literal)
                continue
            _require(self.storage(decl) == token, "copy or argument changes type")
            use = self.reads.get(atom)
            _require(use and not use["mayBeUnassigned"] and 0 < len(use["definitions"]) <= 16,
                     "unproven or excessive reaching definitions")
            for index in use["definitions"]:
                entry = self.reaching.defs[index]
                write = self.reaching.def_nodes[index]
                _require(entry["reachable"] and self.unit.bindings.declaration(write) == decl,
                         "inconsistent reaching declaration")
                if entry["kind"] == "parameter":
                    _require(write in self.caller, "unrecognized entry parameter")
                    note("parameter", write)
                    found.add(write)
                else:
                    _require(entry["kind"] == "assignment" and write in self.writes,
                             "unsupported source update")
                    rhs = _rhs(write)
                    _require(rhs and rhs.end_byte <= atom.start_byte, "cyclic or overlapping copy")
                    note("write", write)
                    stack.append((rhs, depth + 1))
        _require(len(found) == 1, "different or missing reaching sources")
        return next(iter(found)), path

    def rows(self, expected):
        rows, actual = [], []
        for i, (param, expr) in enumerate(zip(self.params, self.args, strict=True)):
            item = dict(index=i, parameter=_at(self.file, param), argument=_at(self.file, expr))
            try:
                source, path = self.trace(expr, self.expected_types[i])
                item.update(origin=_at(self.file, source), path=path, complete=True, reasons=[])
            except Unresolved as exc:
                source = None
                item.update(origin=None, path=[], complete=False, reasons=[str(exc)])
            if expected is not None:
                item.update(expected=_at(self.file, expected[i]),
                            matches=None if source is None else source == expected[i])
            actual.append(source)
            rows.append(item)
        return rows, tuple(actual)


def _verdict(actual, expected):
    if actual == expected:
        return "matched"
    got, need = Counter(actual), Counter(expected)
    if got == need:
        return "permuted"
    if any(count > 1 and count > need[origin] for origin, count in got.items()):
        return "duplicate"
    return "different"


def describe(flow, file: str, node: Node, unit, *, contract=None) -> dict:
    """Inspect a call on normal evaluation. Role judgments require a full explicit contract."""
    if getattr(unit, "lang", None) in {"cpp", "javascript", "typescript", "tsx", "arkts", "python"}:
        from .copy_origins import describe as copies
        return copies(flow, file, node, unit, contract=contract)
    if getattr(unit, "lang", None) == "c":
        from .c_argument_origins import describe as describe_c
        return describe_c(flow, file, node, unit, contract=contract)
    if getattr(unit, "lang", None) in {"go", "rust"}:
        from .positional_origins import describe as positional
        return positional(flow, file, node, unit, contract=contract)
    result = dict(kind="argument-origins", complete=False, arguments=[], caller=None, target=None,
                  call=None, assumptions=[])
    if isinstance(node, Node) and type(file) is str and len(file) <= 1024:
        result.update(call=_at(file, node), **position(node))
    if contract is not None:
        result["verdict"] = "unknown"
    try:
        call = _Call(flow, file, node, unit)
        expected = call.contract(contract) if contract is not None else None
        rows, actual = call.rows(expected)
        reasons = list(dict.fromkeys(reason for row in rows for reason in row["reasons"]))
        result.update(complete=not reasons, reasons=reasons, arguments=rows, target=_at(file, call.target),
                      caller=_at(file, unit.node.child_by_field_name("name")),
                      assumptions=["valid Java", "normal evaluation of the selected call arguments"])
        if not reasons and expected is not None:
            result["verdict"] = _verdict(actual, expected)
        return result
    except Unresolved as exc:
        reason = str(exc)
    except (ValueError, OverflowError, RecursionError):
        reason = "unsupported argument source context"
    return dict(result, reasons=[reason])
