"""Conditional Java values at one explicit chain of direct static calls.

The chain is a query, never an enumeration of a method's callers. Each row
uses its own entry bindings. The analysis stops at the selected expression
or at a proved exclusion; it does not speculate past an unknown guard.
"""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .contexts import _AtCall
from .conversions import _JAVA
from .dataflow import _Budget
from .direct_calls import Unresolved, parameters
from .domain import UNKNOWN, Limit, literal
from .integer_calls import IntegerCalls, _argument, _fits
from .integer_storage import IntegerFlow, _EXTRA, _Interpreter, _SAFE
from .ir import contains
from .model import children, text
from .predicates import JAVA_STORAGE, declared, parts, truth
from .structure import enclosing, position
from .symbols import Owner, _modifiers
from .type_facts import _Inference


@dataclass(frozen=True, slots=True, repr=False)
class InputContextContract:
    """Calls outermost first. None leaves a primitive entry slot unspecified."""
    file: str
    node: Node
    calls: tuple[tuple[str, Node], ...]
    inputs: tuple[tuple[int | bool | None, ...], ...]


_TYPES = JAVA_STORAGE | {"boolean"}
_VALUES = {"identifier", "field_access", "method_invocation", "true", "false",
           "character_literal", "unary_expression", "binary_expression",
           "parenthesized_expression", "cast_expression", "ternary_expression"}
_SITE = "expected an exact Java expression and a continuous explicit call chain"
_ENTRY = "expected 1 to 32 typed primitive entry tuples"
_METHOD = "expected ordinary directly resolved static methods with primitive parameters"
_SCOPE = "unsupported control flow or method shape"
_UNCERTAIN = "unconfirmed expression in the selected evaluation prefix"
_GUARD = "undetermined guard in the selected evaluation prefix"
_CALL = "unconfirmed direct static invocation"
_FIELD = "unconfirmed local object or field binding"
_LIMIT = "input context work limit exceeded"
_MODEL = (
    "well-typed Java with the supplied declarations, normal class initialization and allocation",
    "entry to the outer caller with each joint input tuple; null leaves a primitive unconstrained",
    "left-to-right evaluation through the selected expression, no asynchronous effects",
)
_BOUNDARY = (
    "only the specified static call chain; other callers, external entries and dynamic dispatch are not enumerated",
    "a reached point makes no claim about later expressions or normal method exit",
)


class _Unknown(ValueError):
    pass


class _Observed(Exception):
    """Leave an expression before evaluating any later siblings."""


def _need(ok, message):
    if not ok:
        raise _Unknown(message)


def _location(file, node):
    return dict(file=file, **position(node))


def _check(ev, file, node):
    _need(type(file) is str and 0 < len(file) <= 1024 and isinstance(node, Node)
          and ev.language_of(file) == "java" and ev.exact_node(file, *node.byte_range) == node, _SITE)


def _leaf(node):
    current = node
    for _ in range(24):
        if current.type != "parenthesized_expression":
            return current
        group = children(current)
        _need(len(group) == 1, _SITE)
        current = group[0]
    raise _Unknown(_LIMIT)


def _entry(value, kind):
    if value is None:
        return UNKNOWN
    if kind == "boolean":
        _need(type(value) is bool, _ENTRY)
    else:
        target = _JAVA[kind]
        _need(type(value) is int and -_SAFE <= value <= _SAFE
              and target.lower <= value <= target.upper, _ENTRY)
    return literal(value)


def _primitive(value, *, required):
    _need(value.kind in {"integer", "boolean"}, _UNCERTAIN)
    if not value.exact:
        _need(not required, "selected value depends on an open input")
        return None
    item = value.values[0]
    _need(type(item) is bool or type(item) is int and abs(item) <= _SAFE,
          "integer exceeds exact JSON range")
    return item


@dataclass(frozen=True, slots=True)
class _Method:
    file: str
    unit: object
    params: tuple
    kinds: tuple
    result: str

    @property
    def site(self):
        return _location(self.file, self.unit.node)

    def parameters(self):
        return [dict(_location(self.file, p), index=i, type=self.kinds[i]) for i, p in enumerate(self.params)]


def _edge(caller, call, callee, actuals):
    slots = [dict(index=i, type=callee.kinds[i], argument=_location(caller.file, actual),
                  formal=_location(callee.file, callee.params[i])) for i, actual in enumerate(actuals)]
    return dict(_location(caller.file, call), caller=caller.site, callee=callee.site, parameters=slots)


class _Query:
    """Share type and syntax indexes in the snapshot, only row-local execution state."""

    def __init__(self, backend):
        self.flow = backend
        self.resolver = backend.resolver
        self.index = self.resolver.types._java_index()
        _need(not self.index._incomplete, "incomplete Java declaration context")
        self.methods = {}
        self.targets = {}
        self.files = set()
        self.budget = _Budget()
        self.budget.calls = 256
        self.proof = {}

    def note(self, file, node, role):
        key = file, node, role
        if key not in self.proof:
            _need(len(self.proof) < 128, _LIMIT)
            self.proof[key] = dict(_location(file, node), role=role)

    def method(self, file, node):
        if (file, node) in self.methods:
            return self.methods[file, node]
        _need(len(self.methods) < 32 and node.descendant_count <= 2048 and
              node.end_byte - node.start_byte <= 32_768, _LIMIT)
        self.budget.spend(node.descendant_count)
        if file not in self.files:
            source = self.flow.ev._data[file]
            _need(len(source) <= 512*1024 and b"\\u" not in source, _SCOPE)
            self.files.add(file)
        owner = self.index.owner(file, node)
        _need(isinstance(owner, Owner) and owner.node.type == "class_declaration"
              and not owner.node.child_by_field_name("type_parameters")
              and owner.node not in self.index._inherited and node.type == "method_declaration"
              and node.parent == owner.node.child_by_field_name("body")
              and "static" in _modifiers(node)
              and not _modifiers(node).intersection({"synchronized", "native", "abstract"}), _METHOD)
        params = parameters(node, "java")
        kinds = tuple(declared(p, "java", storage=True) for p in params)
        hint = node.child_by_field_name("type")
        result = ("void" if hint and hint.type == "void_type" and not node.child_by_field_name("dimensions")
                  else declared(node, "java", result=True, storage=True))
        _need(len(params) <= 8 and set(kinds) <= _TYPES and result in _TYPES | {"void"}, _METHOD)
        unit = self.flow.unit_for(node, "java")
        ir = unit.ir
        _need(not ir.reasons and ir.graph is unit.cfg and tuple(ir.params) == params
              and len(ir.code) <= 64 and all(b["kind"] in {"entry", "exit", "branch", "statement", "return"}
                                           for b in ir.blocks), _SCOPE)
        # Reference casts may be stripped as transparent wrappers by the
        # alias IR. They can fail before a subsequent invocation.
        pending = [node]
        while pending:
            child = pending.pop()
            if child.type == "cast_expression":
                typ = child.child_by_field_name("type")
                _need(typ and typ.type == "integral_type", _SCOPE)
            pending.extend(child.named_children)
        method = _Method(file, unit, params, kinds, result)
        self.methods[file, node] = method
        return method

    def resolve(self, file, site):
        if (file, site) not in self.targets:
            _need(len(self.targets) < 64 and site.type == "method_invocation", _CALL)
            receiver = site.child_by_field_name("object")
            _need(not receiver or receiver.type == "identifier", _CALL)
            self.budget.spend(1 + site.descendant_count)
            target = self.resolver.resolve(file, site)
            method = self.method(target.file, target.unit)
            _need(method.params == target.params and len(target.arguments) == len(method.params), _CALL)
            self.targets[file, site] = method, target.arguments
        return self.targets[file, site]

    def point(self, method, node):
        """A skipped projection needs a real read, not an arbitrary byte range."""
        node = _leaf(node)
        ir = method.unit.ir
        _need(node.type in _VALUES or node.type.endswith("_integer_literal"), _SITE)
        _need(any(ins.action.value and contains(ins.action.value, node)
                  for block in ir.code for ins in block), _SITE)
        if node.type == "identifier" and not any(node in ins.reads for block in ir.code for ins in block):
            # A same-spelled constant cannot serve as the name of a method,
            # a receiver type, or the last component of a qualified field.
            _need(node.parent.type not in {"method_invocation", "field_access"}
                  and self.index.primitive_literal(method.unit.node, node) is not None, _SITE)
        return node

    def plan(self, file, node, contract):
        _need(type(contract.calls) is tuple and 1 <= len(contract.calls) <= 4, _SITE)
        chain, links, seen = [], [], set()
        previous = None
        for link in contract.calls:
            _need(type(link) is tuple and len(link) == 2, _SITE)
            source, call = link
            _check(self.flow.ev, source, call)
            caller = self.method(source, enclosing(call))
            _need((not previous or previous is caller) and caller.unit.node not in seen, _SITE)
            seen.add(caller.unit.node)
            callee, arguments = self.resolve(source, call)
            _need(callee.unit.node not in seen, "recursive selected call chain")
            links.append(_edge(caller, call, callee, arguments))
            chain.append((caller, self.point(caller, call)))
            previous = callee
        _need(previous.file == file and previous.unit.node == enclosing(node), _SITE)
        chain.append((previous, self.point(previous, node)))
        return chain, links

    def evaluate(self, method, values, active, point=None, call=False):
        _need(len(active) < 8 and method.unit.node not in active, "nested or recursive invocation limit")
        self.budget.expand()
        self.budget.spend(1 + len(method.unit.ir.slots))
        view = _AtCall(self.flow, method.file, method.unit, self.budget,
                       args=dict(zip(method.params, values, strict=True)))
        _need(not view.reasons and not view.cycles, _SCOPE)
        view.task = self
        view.active = (*active, method.unit.node)
        view.stop = point if call else None
        view.selection = point
        try:
            view.request(self.flow, point or method.unit.node, budget=self.budget)
        except _Observed as hit:
            _need(point is not None, _UNCERTAIN)
            return hit.args[0]
        if point is not None:
            # All visited guards were exact. A visited statement that did
            # not actually observe the selected operand needs a separate
            # proof of short-circuiting, supplied by _Demand below.
            selected = view.ir.selected(point)
            _need(selected and not any(i in view.observed for i in selected), _UNCERTAIN)
            return None
        value, reasons = view.query(method.unit.node)
        _need(not reasons and value.kind in {"integer", "boolean"}, _CALL)
        return value

    def row(self, chain, inputs):
        kinds = chain[0][0].kinds
        _need(type(inputs) is tuple and len(inputs) == len(kinds), _ENTRY)
        values = tuple(_entry(v, k) for v, k in zip(inputs, kinds, strict=True))
        arguments, active = [], ()
        for i, (method, point) in enumerate(chain):
            call = i < len(chain)-1
            answer = self.evaluate(method, values, active, point, call)
            if answer is None:
                return dict(mayReach=False, arguments=arguments)
            if not call:
                return dict(mayReach=True, arguments=arguments, kind=answer.kind,
                            value=_primitive(answer, required=True))
            values = answer
            arguments.append([_primitive(v, required=False) for v in values])
            active += (method.unit.node,)
        raise _Unknown(_SITE)


class _Demand(_Interpreter):
    """Use the integer transfers, but require a determinate evaluation prefix."""

    def walk(self, node):
        value = super().walk(node)
        if self.flow.selection == node:
            raise _Observed(value)
        return value

    def opaque(self, node, reason="unknown-effect"):
        raise _Unknown(_UNCERTAIN)

    def _eval(self, node):
        kind = node.type
        _need(kind in _VALUES or kind == "object_creation_expression" or kind.endswith("_integer_literal"),
              _UNCERTAIN)
        if kind == "identifier":
            slot = self.flow.ir.bindings.declaration(node)
            if slot is None:
                origin = self.flow.task.index.primitive_literal(self.flow.ir.node, node)
                _need(origin is not None, _FIELD)
                self.flow.task.note(self.file, origin, "constant field")
                value = self.flow.owner.constant(origin, "java")
                _need(value.exact, _FIELD)
                return value
            _need(slot in self.frame.env and self.flow.storage[slot] in _TYPES | {"reference"}, _UNCERTAIN)
        if kind == "cast_expression":
            hint = node.child_by_field_name("type")
            _need(hint and hint.type == "integral_type" and text(hint) in JAVA_STORAGE, _UNCERTAIN)
        if kind == "binary_expression":
            _need(len(parts(node)) == 3 and node.child_count <= 16, _UNCERTAIN)
        if kind == "unary_expression":
            _need(len(parts(node)) == 2 and node.child_count <= 8, _UNCERTAIN)
        value = super()._eval(node)
        if (kind == "decimal_integer_literal" and node.parent.type == "unary_expression"
                and parts(node.parent)[0].type == "-"):
            # Its magnitude may only be valid under unary minus.
            return value
        _need(value.kind in {"boolean", "integer", "reference"}, _UNCERTAIN)
        return value

    def _binary_result(self, left, op, right, a, b, width):
        if op in {"/", "%"}:
            _need(b.exact and b.kind == "integer" and b.values[0] != 0, "unconfirmed nonzero divisor")
        if op in _EXTRA:
            _need(width in (32, 64) and a.kind == b.kind == "integer", _UNCERTAIN)
        return super()._binary_result(left, op, right, a, b, width)

    def _flag(self, node, value):
        flag = truth(value, "java")
        _need(flag is not None, _GUARD)
        self.flow.task.note(self.file, node, "guard")
        return flag

    def _skip(self, operand):
        if self.flow.selection and contains(operand, self.flow.selection):
            raise _Observed(None)

    def logical(self, left, value, op, right):
        _need(op in {"&&", "||"}, _UNCERTAIN)
        if self._flag(left, value) == (op == "||"):
            self._skip(right)
            return value
        return self.walk(right)

    def choice(self, node):
        test, yes, no = (node.child_by_field_name(k) for k in ("condition", "consequence", "alternative"))
        _need(test and yes and no, _UNCERTAIN)
        selected, skipped = (yes, no) if self._flag(test, self.walk(test)) else (no, yes)
        self._skip(skipped)
        result = self.walk(selected)
        # A different static type on the other arm could entail promotion.
        _need(self._compatible_arm(skipped, result.kind), _UNCERTAIN)
        return result

    def transfer(self, ins):
        action = ins.action
        _need(action.kind in {"test", "bind", "store", "return", "expr"} and not action.compound, _SCOPE)
        if action.kind == "bind":
            _need(ins.slot is not None and self.flow.storage[ins.slot] in _TYPES | {"reference"}, _SCOPE)
            self.flow.task.note(self.file, ins.region, "definition")
        if action.kind == "store":
            _need(action.target and action.target.type == "field_access", _FIELD)
            self.flow.task.note(self.file, action.target, "field write")
        super().transfer(ins)
        if action.kind == "test":
            self._flag(action.value, self.test)

    def _actual(self, term, value):
        term = _leaf(term)
        if value.kind == "boolean":
            return "boolean"
        _need(value.kind == "integer", _CALL)
        if term.type == "identifier":
            slot = self.flow.ir.bindings.declaration(term)
            # Only a proven primitive_literal can reach this fallback.
            return self.flow.storage[slot] if slot else "int"
        if term.type == "field_access":
            return getattr(self, "_locations", {}).get(term)
        return _argument(_Inference(self.flow.owner.resolver.types), self.file, term)

    def call(self, node):
        # The static qualifier was resolved as a type. No receiver expression
        # or method result is speculatively evaluated before the actuals.
        query = self.flow.task
        method, terms = query.resolve(self.file, node)
        args = tuple(self.walk(term) for term in terms)
        supplied = tuple(self._actual(n, a) for n, a in zip(terms, args, strict=True))
        _need(_fits(supplied, method.kinds), "unconfirmed primitive invocation conversion")
        if node == self.flow.stop:
            raise _Observed(args)
        # A selected call is observed at entry, even if it returns void.
        # Other calls in the prefix must supply a checked primitive result.
        _need(method.result in _TYPES, _CALL)
        query.note(self.file, node, "helper call")
        query.note(method.file, method.unit.node, "helper declaration")
        return query.evaluate(method, args, self.flow.active)

    def allocate(self, node):
        query = self.flow.task
        owner = query.index.owner(self.file, node)
        typ = node.child_by_field_name("type")
        _need(isinstance(owner, Owner) and typ and typ.type == "type_identifier"
              and typ.end_byte - typ.start_byte <= 256, _FIELD)
        target = query.index.declared_type(owner, text(typ))
        _need(isinstance(target, Owner) and target.node.type == "class_declaration"
              and target.node not in query.index._inherited and target.node.descendant_count <= 512
              and not _modifiers(target.node).intersection({"abstract", "sealed"})
              and not query.index._access(owner, target, {"public"}), _FIELD)
        query.budget.spend(target.node.descendant_count)
        body = target.node.child_by_field_name("body")
        _need(body and body.named_child_count <= 16, _FIELD)
        for member in children(body):
            _need(member.type == "field_declaration" and not _modifiers(member)
                  and all(not d.child_by_field_name("value") for d in member.children_by_field_name("declarator")),
                  _FIELD)
        _need(owner.qualified_name.rpartition(".")[0] == target.qualified_name.rpartition(".")[0], _FIELD)
        query.note(self.file, node, "allocation")
        return super().allocate(node)

    def location(self, node, access):
        _need(node.type == "field_access" and access[0].type == "identifier", _FIELD)
        obj, key = super().location(node, access)
        _need(obj.ref and key is not None and obj.ref in self.frame.heap, _FIELD)
        member = self.flow.owner.fields.get(obj.ref, key)
        _need(member and member[0] in _TYPES, _FIELD)
        self.flow.task.note(member[1].file, member[1].node, "field")
        return obj, key


class _Backend(IntegerFlow):
    interpreter = _Demand

    @staticmethod
    def instructions(unit):
        # Exclude nested writes; the shared Java storage policy still applies.
        return unit.ir


def describe(flow, file, node, unit, *, contract: InputContextContract | None = None):
    """Describe just the supplied input rows. Never infer all-caller coverage."""
    site = position(node) if isinstance(node, Node) else {}
    base = dict(kind="input-contexts", scope="selected-call-chain", allCallersCovered=None,
                limitations=list(_BOUNDARY), **site)
    try:
        _need(type(contract) is InputContextContract and type(contract.file) is str
              and contract.file == file and isinstance(contract.node, Node) and contract.node == node, _SITE)
        _need(type(contract.inputs) is tuple and 1 <= len(contract.inputs) <= 32, _ENTRY)
        _check(flow.ev, file, node)
        _need(getattr(unit, "node", None) == enclosing(node) and unit.lang == "java", _SITE)
        if not hasattr(flow, "_input_contexts"):
            resolver = IntegerCalls(flow.ev, unit_for=flow.unit_for)
            flow._input_contexts = _Backend(flow.ev, resolver, flow.unit_for)
        query = _Query(flow._input_contexts)
        chain, links = query.plan(file, node, contract)
    except (ValueError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, (_Unknown, Unresolved, Limit)) else _SITE
        return dict(base, complete=False, selectedComplete=False, reasons=[reason],
                    assumptions=[], contexts=[], entryParameters=[], calls=[], evidence=[])
    rows, reasons = [], set()
    for index, values in enumerate(contract.inputs):
        try:
            result = query.row(chain, values)
            rows.append(dict(index=index, complete=True, reasons=[], **result))
        except (ValueError, RecursionError) as exc:
            reason = str(exc) if isinstance(exc, (_Unknown, Unresolved, Limit)) else _UNCERTAIN
            reasons.add(reason)
            rows.append(dict(index=index, complete=False, reasons=[reason], mayReach=None, arguments=[]))
    return dict(base, complete=not reasons, selectedComplete=not reasons, reasons=sorted(reasons),
                entryParameters=chain[0][0].parameters(), calls=links, contexts=rows,
                assumptions=list(_MODEL), evidence=list(query.proof.values()))
