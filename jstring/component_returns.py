"""Bounded call-site-sensitive substitution into a local component graph."""

from dataclasses import dataclass

from .argument_returns import _actual, _scope
from .argument_sources import _CALL, _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import Target
from .event_order import _Unknown
from .name_checks import _check, _name
from .local_components import _Local, _describe
from .model import children
from .ticket_returns import _return_value

_CALLS = 16
_SHAPE = "expected one same-file scalar return with direct positional arguments"


def describe(callers, file, node, unit, *, argument=False, eager=False, local_returns=False,
             text_returns=False, accumulators=False, local_writers=False):
    model = _LocalExpressions if local_returns else _Expressions
    if text_returns:
        model = _AccumulatorExpressions if accumulators else _TextExpressions
        if local_writers:
            model = _WriterExpressions
    result = _describe(callers, file, node, unit, model, argument=argument, eager=eager)
    result["scope"] = "function-return-components"
    result["assumptions"].append(
        "same-file direct positional calls only, helper parameters substituted by occurrence")
    if text_returns:
        from .text_components import note
        result["returns"] = "text"
        result["assumptions"].append(note(unit.lang))
    elif local_returns:
        from .component_locals import _NOTE
        result["returns"] = "locals"
        result["assumptions"].append(_NOTE)
    if accumulators:
        from .accumulator_origins import assumption
        result["storage"] = "accumulators"
        result["assumptions"].append(assumption(unit.lang))
        if local_writers:
            from .accumulator_writes import NOTE
            result["writes"] = "local"
            result["assumptions"].append(NOTE)
    return result


@dataclass(frozen=True, eq=False, slots=True)
class _Frame:
    # The graph id identifies the invocation, even when another invocation
    # traverses the very same syntax for a nested call.
    call: int
    unit: object
    target: Target
    parent: object
    depth: int
    definitions: dict | None = None


class _Expressions(_Local):
    expand = True
    accumulators = False
    local_writers = False
    writer_literals = None
    locals_pending = None
    text_links = None

    def solve(self, node, *, argument=False):
        self.return_scopes = {}
        self.calls = 0
        try:
            answer = super().solve(node, argument=argument)
        except _Unknown as exc:
            raise Unsupported(str(exc)) from None
        total = sum(1 + sum(k in row for k in ("formal", "argument", "returned", "target"))
                    + sum("definition" in edge for edge in row.get("edges", ()))
                    for row in self.nodes)
        if self.accumulators:
            total += sum(len(r.get("storageEvents", ())) for r in self.nodes)
            if self.local_writers:
                from .accumulator_writes import extra_sites
                total += sum(extra_sites(r) for r in self.nodes)
        if total > self.limits.sites:
            raise Exhausted("returned component evidence limit exceeded")
        return answer

    def visit(self, node, depth, frame=None):
        result = super().visit(node, depth, frame)
        if frame is None and self.writer_literals and node in self.writer_literals:
            # Formal operands are substituted at the call. A constant written
            # in the helper keeps the file and byte span of its own declaration.
            source = self.text_links.index.files[self.writer_literals[node]]
            entry = self.nodes[result[0]]
            _check(entry["kind"]=="literal" and entry["literalKind"]=="string", _SHAPE)
            entry["site"] = _at(source,node)
        return result

    def expand_children(self, node, row, frame):
        if self.native_plan is not None and node.type == "identifier":
            from .native_origins import read
            return read(self, node, row, frame)
        if node.type in _CALL:
            if self.accumulators and frame is None:
                from .accumulator_origins import materializes, components
                if materializes(self,node):
                    return components(self, node, row)
            return self.invoke(node, row, frame)
        if frame is not None:
            if node.type == "identifier":
                params = frame.target.params
                bindings = frame.unit.bindings
                formal = bindings.declaration(node)
                if frame.definitions and formal in frame.definitions:
                    rhs = frame.definitions[formal]
                    _check(rhs.end_byte <= node.start_byte, "expected an earlier local definition")
                    self.locals_pending.discard((frame.call, formal))
                    return "read", [(rhs, formal)], frame
                _check(formal in params and bindings.unchanged_parameter(node), _SHAPE)
                index = params.index(formal)
                actual = frame.target.arguments[index]
                if self.text_returns:
                    self.locals_pending.discard((frame.call, actual))
                parent_file = self.file if frame.parent is None else frame.parent.target.file
                row.update(index=index, formal=_at(frame.target.file, formal), argument=_at(parent_file, actual))
                return "return-argument", [(actual, None)], frame.parent
            _check(node.type in {"parenthesized_expression", "binary_operator", "binary_expression"}
                   or self.eager and node.type in {"unary_operator", "unary_expression"},
                   _SHAPE)
        op, refs = self.children(node, row)
        return op, refs, frame

    def invoke(self, call, row, frame):
        depth = 1 if frame is None else frame.depth + 1
        self.calls += 1
        if depth > self.limits.depth or self.calls > _CALLS:
            raise Exhausted("returned component call limit exceeded")
        owner = self.unit if frame is None else frame.unit
        file, lang = self.file, owner.lang
        self.spend(call.descendant_count)
        if self.text_links:
            target = self.text_links.resolve(owner,call)
        else:
            fn = call.child_by_field_name("function") or call.child_by_field_name("name")
            key = _name(fn)
            _check(children(call) == [fn, call.child_by_field_name("arguments")]
                   and (self.native_plan is not None or not owner.bindings.issues)
                   and not owner.bindings.declaration(fn), _SHAPE)
            target = self.callers.resolver.resolve(file, call)
            _check(target.file == file, _SHAPE)
        minimum = 0 if self.locals_pending is not None else 1
        _check(minimum <= len(target.arguments) <= 8, _SHAPE)
        current = frame
        while current is not None:
            _check(target.unit != current.unit.node, "recursive component return")
            current = current.parent
        _check(target.unit != self.unit.node, "recursive component return")
        callee = self.callers.unit_for(target.unit, lang)
        # The local prefix has its own scalar syntax and effect checks below.
        # Follow the same storage contract as the entry component graph.
        if self.native_plan is not None:
            from .native_origins import plan
            checked = plan(self, callee)
            _check(checked.result is not None and checked.params == target.params, _SHAPE)
            signature = checked.params
        elif self.locals_pending is not None:
            signature = self.signature(target.file, callee, component_storage=True)
        else:
            signature = self.signature(file, callee)
        _check(signature == target.params and (self.native_plan is not None or not callee.bindings.issues), _SHAPE)
        if not self.text_links:
            _scope(self, file, owner, target, key)
        definitions = None
        if self.locals_pending is not None:
            if self.native_plan is not None:
                returned, definitions = checked.result, checked.values
            else:
                if self.text_returns:
                    from .text_components import bindings
                    returned, definitions = bindings(self, target, lang, row=row)
                else:
                    from .component_locals import bindings
                    returned, definitions = bindings(self, target, lang)
            self.locals_pending.update((row["id"], decl) for decl in definitions)
        else:
            returned = _return_value(target, lang)
        # Validate all arguments, including ignored ones. Only a formal that
        # occurs in the returned expression can add an actual as a data leaf.
        check = _actual
        if self.text_returns:
            from .text_components import validate_actual
            check = validate_actual
        elif self.eager:
            from .eager_operators import validate_actual
            check = validate_actual
        for actual in target.arguments:
            required = check(self, owner, actual)
            if self.text_returns and required:
                # A discarded call could have effects. Only discharge it when
                # substitution below visits that entire actual expression.
                self.locals_pending.add((row["id"], actual))
        row.update(target=_at(target.file, target.unit), returned=_at(target.file, returned))
        child = _Frame(row["id"], callee, target, frame, depth, definitions)
        return "call-return", [(returned, None)], child


class _LocalExpressions(_Expressions):
    def solve(self, node, *, argument=False):
        from .component_locals import pending
        self.locals_pending = set()
        answer = super().solve(node, argument=argument)
        pending(self)
        return answer


class _TextExpressions(_LocalExpressions):
    text_returns = True


class _AccumulatorExpressions(_TextExpressions):
    accumulators = True


class _WriterExpressions(_AccumulatorExpressions):
    local_writers = True
