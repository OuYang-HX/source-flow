"""Same-file, single-return helpers evaluated on the caller's Boolean rows."""

from .argument_returns import _scope
from .argument_sources import _CALL
from .callers import Callers
from .decision_errors import Exhausted
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .guard_values import UnmodeledCondition, expect
from .name_checks import _ECMA, _name
from .guards import _MAX_DEPTH, _MAX_PARAMS, _strip
from .model import children
from .scalar import _parts as parts
from .structure import SyntaxIndexExhausted
from .record_text import _RecordPaths
from .text_choices import _OPERATORS, _domain, unknown as _unknown
from .primitive_returns import _SHAPE, _body, _hint

_PURE = _OPERATORS | {"unary_expression", "not_operator", "ternary_expression",
                      "conditional_expression", "parenthesized_expression", "non_null_expression"}


def _primitive(values, hint):
    expect(values and all(sort in {str, bool} and (hint is None or hint is sort)
                          for sort, _ in values), "expected primitive Boolean or text values")
    return values


class _Returns(_RecordPaths):
    multiple = True

    def __init__(self, file, unit, flow, local_helpers=False, transforms=False):
        super().__init__(file, unit, flow)
        # Only the namespace checks need a callers view. No reverse index.
        self.callers = None
        self.field_targets = frozenset(ins.action.target for code in self.ir.code for ins in code
                                       if ins.action.kind == "store" and not ins.action.compound)
        self.return_scopes = {}
        self.sites = {}
        self.operations = {} if transforms else None
        self.bodies = {}
        self.prefixes = {} if local_helpers else None

    def store(self, ins, env, active):
        if ins.action.kind == "parallel":
            from .go_parallel import store
            return store(self,ins.action.value,env,active)
        return super().store(ins,env,active)

    def _operation(self, node):
        if node.type in _CALL:
            return True
        if self.operations is None:
            return False
        if self.lang == "go":
            return node.type == "slice_expression"
        if self.lang == "python" and node.type == "subscript":
            sub = node.child_by_field_name("subscript")
            return sub is not None and sub.type == "slice"
        return False

    def prepare(self, call, owner, stack):
        if call in self.sites:
            return self.sites[call]
        self.spend(call.descendant_count)
        if self.operations is not None:
            from .literal_text import plan
            op = plan(call, self.lang, owner.bindings)
            if op is not None:
                self.sites[call] = self.operations[call] = op
                return op
        fn = call.child_by_field_name("function") or call.child_by_field_name("name")
        key = _name(fn)
        expect(children(call) == [fn, call.child_by_field_name("arguments")]
               and not owner.bindings.issues and not owner.bindings.declaration(fn), _SHAPE)
        target = self.flow.resolver.resolve(self.file, call)
        expect(target.file == self.file and target.unit not in stack, _SHAPE)
        if len(stack) > _MAX_DEPTH or len(target.params) > _MAX_PARAMS:
            raise Exhausted("text helper depth or parameter limit exceeded")
        if self.lang != "go":
            if self.callers is None:
                self.callers = Callers(self.flow.ev, self.flow.resolver, self.flow.unit_for)
            _scope(self, self.file, owner, target, key, field_targets=self.field_targets)
        if target.unit not in self.bodies:
            self.spend(target.unit.descendant_count)
            unit = self.flow.unit_for(target.unit, self.lang)
            name = target.unit.child_by_field_name("name")
            expect(_domain(self.flow, self.file, name, unit, composed=True,
                           transforms=self.operations is not None) == target.params
                   and not unit.bindings.issues, _SHAPE)
            terminal, prefix = None, ()
            if self.prefixes is not None:
                from .text_locals import statements
                terminal, prefix = statements(target, self.lang, _hint)
                self.prefixes[target.unit] = prefix
            body = _body(target, self.lang, terminal)
            nested = stack + (target.unit,)
            readable = set()
            for slot, expr, _ in prefix:
                self.validate(expr, unit, nested, 0, readable)
                readable.add(slot)
            self.validate(body[0], unit, nested, 0, readable)
            self.bodies[target.unit] = body
        expect(len(target.params) == len(target.arguments), _SHAPE)
        self.sites[call] = target
        return target

    def validate(self, node, owner, stack, depth, readable):
        # Check both arms, even if this invocation skips one. Pre-bind each
        # helper read to its lexical slot, never to a caller's spelling.
        if depth > _MAX_DEPTH or node.child_count > 16:
            raise Exhausted("text helper expression limit exceeded")
        if node.type == "identifier":
            slot = owner.bindings.declaration(node)
            expect(slot in readable or slot in owner.ir.params and owner.bindings.unchanged_parameter(node), _SHAPE)
            self.slots[node] = slot
            return
        if node.type in {"true", "false", "boolean_literal", "string", "string_literal",
                         "interpreted_string_literal"}:
            expect(not any(c.type == "interpolation" for c in children(node)), _SHAPE)
            return
        if self._operation(node):
            items = self.prepare(node, owner, stack).arguments
        else:
            expect(node.type in _PURE, _SHAPE)
            if node.type == "unary_expression":
                expect(parts(node)[0].type == "!", _SHAPE)
            items = children(node)
        for item in items:
            self.validate(item, owner, stack, depth + 1, readable)

    def evaluate(self, node, env, active, depth=0):
        if not active or node is None or not self._operation(_strip(node)):
            return super().evaluate(node, env, active, depth)
        if depth > _MAX_DEPTH or node.child_count > 16:
            raise Exhausted("text helper expression limit exceeded")
        self.spend()
        call = _strip(node)
        target = self.prepare(call, self.unit, (self.unit.node,))
        if self.operations is not None and call in self.operations:
            from .literal_text import apply
            return apply(self, call, target, env, active, depth)
        returned, hints, result = self.bodies[target.unit]
        self.note("helper call", call)
        self.note("helper return", returned)
        # Bind eagerly, including ignored arguments. Each invocation gets a
        # fresh environment but shares work, evidence and expansion budgets.
        local = {}
        for slot, actual, hint in zip(target.params, target.arguments, hints, strict=True):
            self.note("helper parameter", slot)
            self.note("helper argument", actual)
            local[slot] = _primitive(self.evaluate(actual, env, active, depth + 1), hint)
        if self.prefixes is not None:
            for slot, expr, hint in self.prefixes[target.unit]:
                self.spend()
                self.note("helper local", slot)
                self.note("helper initializer", expr)
                local[slot] = _primitive(self.evaluate(expr, local, active, depth + 1), hint)
        return _primitive(self.evaluate(returned, local, active, depth + 1), result)


def unknown(reason=None):
    data = _unknown(reason)
    data["scope"] = "composed-text"
    data["assumptions"].append("arguments evaluated left to right up to this selection")
    data["assumptions"].append("ordinary local records with initialized own text fields")
    data["assumptions"].append("same-file direct helpers with a single primitive return expression")
    data["assumptions"].append("Java records limited to transparent static nested holders with text reads")
    return data


def describe(flow, file, node, unit, *, alignment=None, observe_argument=False, local_helpers=False, transforms=False,
             common_literals=False):
    data = unknown()
    if transforms:
        data["assumptions"].append("standard unmodified string operations over primitive Unicode text")
    if local_helpers:
        data["assumptions"].append("up to eight single-assignment primitive locals before each helper return")
    try:
        expect(unit.lang in _ECMA | {"python", "java", "go"}, _SHAPE)
        if unit.lang=="go" and transforms and unit.bindings.issues:
            from .go_parallel import prepare
            unit = prepare(unit)
        formals = _domain(flow, file, node, unit, expressions=True, composed=True,
                          observe_argument=observe_argument, allow_exit=local_helpers, transforms=transforms,
                          common_literals=common_literals)
        paths = _Returns(file, unit, flow, local_helpers, transforms)
        paths.common_literals = common_literals
        if unit.lang == "go":
            from .go_composed import prepare_entry
            prepare_entry(paths, node)
        report = paths.choices(node, formals)
    except (Exhausted, IndexLimit, SyntaxIndexExhausted, RecursionError) as exc:
        data.update(status="exhausted", reasons=[str(exc) or "text helper nesting limit exceeded"])
    except (UnmodeledCondition, Unresolved, _Unknown) as exc:
        data.update(reasons=[str(exc)])
    else:
        data.update(complete=True, status="solved", **report)
        if alignment is not None:
            alignment.record(data, paths.text_rows)
    return data
