"""On-demand forward fixed points for a selected expression or function.

Each analysis is rooted in the requested unit. Only exact direct calls may
instantiate another unit. Nested frames share work and expansion limits.
"""
from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass, replace
from functools import cached_property, partial

from .builtin_names import BuiltinNames
from .call_values import CallValues
from .cycles import cyclic
from .direct_calls import IndexLimit, Unresolved
from .domain import UNKNOWN, Address, Datum, Limit, Step, WorkLimit, evidence, join, literal
from .field_types import JavaFields
from .predicates import converted, declared, truth
from .review_scope import _CONTAINERS
from .scalar import scalar
from .state_expressions import Interpreter
from .state_memory import Frame, Shape
from .structure import FUNCTIONS, position

_EXCEPTIONAL = {"throw", "exception", "uncaught"}
_CALLABLE_EXPRESSIONS = {"lambda", "lambda_expression", "closure_expression", "func_literal",
                         "arrow_function", "function_expression", "generator_function"}


class _Budget:
    def __init__(self):
        self.remaining, self.calls = 32_768, 64

    def spend(self, amount=1):
        self.remaining -= amount
        if self.remaining < 0:
            raise WorkLimit("data-flow work limit exceeded")

    def expand(self):
        self.calls -= 1
        if self.calls < 0:
            raise WorkLimit("data-flow call limit exceeded")


def _tag_shape(shape, path):
    return replace(shape, fields={k: v.via(path) for k, v in shape.fields.items()},
                   steps=evidence(shape.steps, path))


def _entry(ir, file, storage, args, heap):
    frame = Frame(heap=dict(heap))
    for decl in ir.params:
        value = args.get(decl, UNKNOWN)
        if ir.lang == "java" and storage[decl] == "reference" and decl not in args:
            # Distinct parameters may denote the same object. Writes invalidate
            # other parameter shapes, and a symbolic reference may still be null.
            address = Address(file, decl, ())
            frame.allocate(address, Shape("parameter", {}))
            value = Datum(kind="reference", ref=address)
        frame.env[decl] = converted(value, storage[decl]).via({Step(file, decl, "parameter")})
    return frame


class _Analysis:
    def __init__(self, owner, file, unit, budget, *, args=None, heap=None, context=(), stack=(),
                 repeated=False):
        self.owner, self.file, self.ir = owner, file, owner.instructions(unit)
        self.context, self.budget = context, budget
        self.stack = (*stack, unit.node)
        self.repeated, self.capture = repeated, not stack
        self.opaque = set()
        self.observed, self.exit, self.reasons = {}, None, self.ir.reasons
        if not self.reasons and not owner.primitive_context(file, self.ir.lang):
            self.reasons = ["shadowed or uncertain primitive type"]
        if self.reasons:
            self.owner = None
            return
        self.c_bool = partial(owner.ev._c_bool_context, file) if unit.lang == "c" else None
        c_bool = self.c_bool if unit.node.type == "function_definition" else None
        # The optional width-aware interpreter shares IR, never flow facts.
        self.storage_type = owner.storage_type
        storage = self.storage = {slot: self.storage_type(slot, unit.lang, c_bool=c_bool) for slot in self.ir.slots}
        self.cycles = cyclic(self.ir.edges, [[dst for dst, _ in s] for s in self.ir.succ])
        self.body = unit.node.child_by_field_name("body")
        self.frontier = [None] * len(self.ir.code)
        self.frontier[0] = _entry(self.ir, file, storage, args or {}, heap or {})
        self.done = set()
        self.predecessors = None
        self.costs = {}
        if self.capture:
            self.observed[0] = self.frontier[0].env
        else:
            self._solve(None)
        self.owner = None  # No reverse reference from a cached report to its snapshot.

    def implicit_return(self, block, node):
        if node is None or self.body is None:
            return False
        if self.body == node and self.ir.node.type in {"lambda", "arrow_function", "closure_expression"}:
            return True
        if self.ir.lang != "rust" or not any(dst == 1 and label == "next" for dst, label in self.ir.succ[block]):
            return False
        stmt = self.ir.nodes[block]
        return stmt.parent == self.body and stmt.type != "expression_statement"

    def request(self, owner, node, *, budget=None):
        """Expand only the predecessor closure of this point, including loop back edges.

        A closed region cannot have a predecessor outside itself. Its exits can
        seed later requests without running any of its instructions again.
        """
        if self.reasons or budget is None and len(self.done) == len(self.ir.code):
            return
        if node == self.ir.node:
            required = set(range(len(self.ir.code)))
        else:
            work = list(self.ir.selected(node))
            if not work or budget is None and all(block in self.done for block in work):
                return
            if self.predecessors is None:
                self.predecessors = [[] for _ in self.ir.code]
                for edge in self.ir.edges:
                    self.predecessors[edge["to"]].append(edge["from"])
            required = set()
            while work:
                block = work.pop()
                if block not in required:
                    required.add(block)
                    work.extend(self.predecessors[block])
        # Shared budgets must count a warm partition exactly as a cold one.
        self.budget = _Budget() if budget is None else budget
        # Charge prior work only if this query depends on it. Cache warmth
        # must neither bypass a limit nor let an unrelated branch exhaust it.
        for block in self.done & required:
            cost, calls = self.costs.get(block, (0, 0))
            self.budget.spend(cost)
            self.budget.calls -= calls
            if self.budget.calls < 0:
                raise WorkLimit("data-flow call limit exceeded")
        self.owner = owner
        try:
            self._solve(required - self.done)
        finally:
            self.owner = None
        self.done.update(required)

    def _solve(self, required):
        ir = self.ir
        incoming = self.frontier
        initial = [0] if required is None else [i for i in sorted(required) if incoming[i] is not None]
        queue, queued = deque(initial), set(initial)
        visits = [0] * len(ir.code)
        while queue:
            src = queue.popleft()
            queued.remove(src)
            if src == 1:
                continue
            visits[src] += 1
            start_steps, start_calls = self.budget.remaining, self.budget.calls
            self.budget.spend(1 + len(incoming[src].env) // 8 + len(incoming[src].heap))
            run = self.owner.interpreter(self, src, incoming[src].copy())
            throwing = any(k == "exception" for _, k in ir.succ[src])
            partial = incoming[src] if throwing else None
            for ins in ir.code[src]:
                run.transfer(ins)
                if throwing:
                    partial = partial.merged(run.frame)
            if self.capture and src != 0:
                self.observed[src] = run.observed
            for dst, label in ir.succ[src]:
                self.budget.spend()
                if dst == 1 and label in _EXCEPTIONAL:
                    continue
                if label == "exception":
                    out = partial.copy()
                    # An interrupted call may have written a reachable field
                    # between its observed input and its normal output.
                    out.heap.clear()
                    out.result = None
                elif label in {"true", "false"}:
                    yes = label == "true"
                    flag = truth(run.test, ir.lang)
                    if flag is not None and flag != yes:
                        continue
                    out = run.frame.copy()
                    test = ir.nodes[src]
                    out.guards = evidence(out.guards, run.test.steps, {Step(self.file, test, "guard")})
                    if not run.assume(test, yes, out, ir, c_bool=self.c_bool, constants=run.constants):
                        continue
                elif label in {"case", "default", "no-match"}:
                    out = run.frame.copy()
                    out.guards = evidence(out.guards, run.test.steps, {Step(self.file, ir.nodes[src], "guard")})
                else:
                    out = run.frame
                prev = incoming[dst]
                if prev is not None:
                    widen = ir.blocks[dst]["kind"] == "loop" and visits[dst] >= 3
                    out = prev.merged(out, widen=widen)
                    if prev == out:
                        continue
                incoming[dst] = out
                if dst not in queued and (required is None or dst in required):
                    queued.add(dst)
                    queue.append(dst)
            if self.capture:
                prior, calls = self.costs.get(src, (0, 0))
                self.costs[src] = (prior + start_steps - self.budget.remaining,
                                   calls + start_calls - self.budget.calls)
        if required is None or 1 in required:
            self.exit = incoming[1]
        if required is not None:
            for block in required:
                incoming[block] = None
        else:
            self.frontier = None

    def _numeric(self, node, args):
        """Reuse the bounded scalar summary cache when all inputs are already known."""
        if any(not a.exact or a.kind not in {"integer", "float", "boolean"} for a in args):
            return None
        fact = self.owner.calls.apply_constants(self.file, node, tuple(a.values[0] for a in args))
        if not fact["complete"] or len(self.stack) + len(fact["calls"]) > 8:
            return None
        # A memo hit must pay for nested calls, just like a fresh expansion.
        for _ in fact["calls"][1:]:
            self.budget.expand()
        self.budget.spend(len(fact["calls"]))
        steps = set()
        for call in fact["calls"]:
            for item, role in ((call, "callee"), (call["site"], "call")):
                pos = item["byteOffset"]
                found = self.owner.ev.exact_node(item["file"], pos["start"], pos["end"])
                if found is None:
                    return None
                steps.add(Step(item["file"], found, role))
        return literal(fact["value"]).via(steps, *(a.steps for a in args))

    def invoke(self, run, node, args, receiver=None):
        self.budget.expand()
        try:
            target = self.owner.resolver.resolve(self.file, node)
        except IndexLimit:
            return run.opaque(node, "call-index-limit")
        except Unresolved:
            return run.unresolved(node, args, receiver)
        if target.unit in self.stack or len(self.stack) >= 8 or len(args) != len(target.params):
            return run.opaque(node, "recursive-or-deep-call")
        if (value := self.owner.immediate(self, run, node, target, args)) is not None:
            return value
        lang = self.owner.ev.language_of(target.file)
        unit = self.owner.unit_for(target.unit, lang)
        ir = self.owner.instructions(unit)
        if ir.reasons or tuple(ir.params) != target.params:
            return run.opaque(node, "unsupported-callee")
        c_bool = partial(self.owner.ev._c_bool_context, target.file) if lang == "c" else None
        if lang in {"c", "cpp", "rust"} and any(
                declared(p, lang, c_bool=c_bool) == "unknown" for p in target.params):
            return run.opaque(node, "unsupported-parameter")
        # Unmodeled Java instance fields must not stand in for a caller's receiver.
        steps = {Step(self.file, node, "call"), Step(target.file, target.unit, "callee")}
        nested = _Analysis(self.owner, target.file, unit, self.budget, args=dict(zip(target.params, args, strict=True)),
                           heap=run.frame.heap, context=(*self.context, node), stack=self.stack,
                           repeated=run.repeated)
        end = nested.exit
        if end is None:
            return run.opaque(node, "unresolved-exit")
        if nested.opaque:
            self.opaque.add(node)
        run.frame.losses = evidence(run.frame.losses, end.losses)
        if nested.opaque and lang == "cpp":
            run.frame.forget(lang)
        run.frame.heap = {address: shape if run.frame.heap.get(address) == shape else _tag_shape(shape, steps)
                          for address, shape in end.heap.items()}
        if end.result is None:
            return UNKNOWN.via(steps)
        return converted(end.result, self.storage_type(target.unit, lang, result=True, c_bool=c_bool)).via(steps)

    def query(self, node):
        if self.reasons:
            # A failure may be reused at many sites and by the IR report.
            return UNKNOWN, self.reasons.copy()
        if node == self.ir.node:
            if self.exit is None or self.exit.result is None:
                return UNKNOWN, ["no modeled return value"]
            kind = self.storage_type(self.ir.node, self.ir.lang, result=True, c_bool=self.c_bool)
            value = converted(self.exit.result, kind)
            return value, []
        values = [row[node] for row in self.observed.values() if node in row]
        if not values:
            return UNKNOWN, ["unreachable or unmodeled expression"]
        result = values[0]
        for value in values[1:]:
            result = join(result, value)
        return result, []

    def independent(self, node, value):
        # An explicitly selected, exact scalar in straight-line code is a
        # narrower PR question than whether anything changed in this function.
        # A consumer is evaluated after its arguments. An unresolved consumer
        # does not change the scalar already observed at the selected argument.
        consumers_only = all(call.start_byte >= node.end_byte or
                             (call.type in {"method_invocation", "call", "call_expression"}
                              and call != node and call.start_byte <= node.start_byte and node.end_byte <= call.end_byte)
                             for call in self.opaque)
        return (self.capture and consumers_only and node != self.ir.node and value.exact
                and self.ir.node.type in FUNCTIONS and not self.cycles
                and all(b["kind"] in {"entry", "exit", "statement", "return"} for b in self.ir.blocks)
                and all(s.role in {"definition", "parameter", "call", "callee"} for s in value.steps))


def _headers(file, scope):
    rows = []
    for _ in range(64):
        if scope is None:
            return rows
        if scope.type in FUNCTIONS or scope.type in _CONTAINERS:
            body = scope.child_by_field_name("body")
            if not body or body.start_byte <= scope.start_byte or len(rows) == 12:
                break
            row = dict(file=file, role="signature", **position(scope))
            row["byteOffset"]["end"] = body.start_byte
            rows.append(row)
        scope = scope.parent
    return []


def _render(key, value, reasons):
    if key == "reachability":
        from .reachability import unknown
        return unknown(reasons)
    steps = [dict(file=s.file, role=s.role, **position(s.node)) for s in sorted(
        value.steps, key=lambda s: (s.file, s.node.start_byte, s.node.end_byte, s.role))]
    item = dict(kind=value.kind, nullness=value.nullness, evidence=steps)
    if key == "constraints":
        if value.kind == "integer" and (value.lower is not None or value.upper is not None):
            item["interval"] = {"lower": value.lower, "upper": value.upper}
        if not reasons and value.nullness == "maybe" and "interval" not in item:
            reason = ("direct call index limit exceeded" if any(s.role == "call-index-limit" for s in value.steps)
                      else "no proven constraint")
            reasons = [reason]
    elif value.values:
        if value.exact:
            item["value"] = value.values[0]
        else:
            item.update(kind="finite", elementKind=value.kind, value=list(value.values))
    elif not reasons:
        diagnoses = {"unresolved-call": "unresolved direct call", "unknown-effect": "unknown side effect",
                     "call-index-limit": "direct call index limit exceeded",
                     "recursive-or-deep-call": "recursive or deep call", "unsupported-callee": "unsupported callee",
                     "unresolved-exit": "unresolved call exit", "unsupported-parameter": "unsupported parameter",
                     "in-place-update": "unmodeled in-place update", "unmodeled-allocation": "unmodeled allocation"}
        reasons = sorted({diagnoses[s.role] for s in value.steps if s.role in diagnoses}) or ["no finite scalar proof"]
    return dict(item, complete=not reasons, reasons=reasons)


@dataclass(frozen=True, slots=True)
class _Stopped:
    """Cache the category without retaining any exception or traceback."""
    reason: str
    exhausted: bool

    def result(self, key, typed):
        report = _render(key, UNKNOWN, [self.reason])
        if typed and self.exhausted:
            report["status"] = "exhausted"
        return report


class DataFlow:
    """Bounded to one Inspector. No query data is shared with an updated snapshot."""

    interpreter = Interpreter
    typed_stops = False
    storage_type = staticmethod(declared)
    plain_field_roots = True
    java_elements = {b"int": "integer", b"boolean": "boolean", b"String": "string", b"double": "float"}

    def immediate(self, caller, run, node, target, args):
        """Apply a shortcut only if it can preserve this query's evidence contract."""
        return caller._numeric(node, args)

    @staticmethod
    def instructions(unit):
        return unit.ir

    def __init__(self, evaluator, resolver, unit_for, *, calls=None):
        self.ev, self.resolver, self.unit_for = evaluator, resolver, unit_for
        self.calls = calls or CallValues(evaluator, resolver, unit_for=unit_for)
        self.names = BuiltinNames(evaluator)
        self.fields = JavaFields(resolver, storage_type=self.storage_type, plain_roots=self.plain_field_roots)
        self.cache, self.literals, self.failed = OrderedDict(), {}, OrderedDict()
        self.primitive_files = {}
        self.reports = OrderedDict()
        self.report_weight = self.unit_weight = 0

    @cached_property
    def go_integer_indexes(self):
        """Optional local declaration tables. Never transfer across snapshots."""
        return OrderedDict()

    @cached_property
    def text_encodings(self):
        """At most a small number of checked source headers per snapshot."""
        return OrderedDict()

    def primitive_context(self, file, lang):
        if lang not in {"go", "rust"}:
            return True
        if file not in self.primitive_files:
            types = self.resolver.types
            try:
                if lang == "go":
                    for token in ("int", "bool", "float64", "string", "true", "false", "nil"):
                        types._go_builtin(file, token)
                    ok = True
                else:
                    ok = not ({b"i32", b"f64", b"bool"} & types._table(file).keys())
            except Unresolved:
                ok = False
            self.primitive_files[file] = ok
        return self.primitive_files[file]

    def constant(self, node, lang, c_bool=None):
        if node not in self.literals:
            result = scalar(node, lang, c_bool=c_bool)
            value = (literal(result["value"]) if result["complete"] and result["kind"] not in {"array", "object"}
                     else UNKNOWN)
            if len(self.literals) >= 4096:
                self.literals.clear()
            self.literals[node] = value
        return self.literals[node]

    def describe(self, key, file, node, unit):
        # Retain more compact observations than live worklists. Alternating
        # among many edited files should not thrash the solver cache.
        point = file, node, key
        if point in self.reports:
            self.reports.move_to_end(point)
            return self.reports[point][0]
        result = self._evaluate(key, file, node, unit)
        if node == unit.node and node.type in _CALLABLE_EXPRESSIONS and key in {"state", "constraints"}:
            # A function expression is also a possible operand. Expose the
            # distinction between its return summary and the callable itself.
            # Ordinary declarations keep the existing whole-unit schema.
            result["point"] = "function-return"
        value = result.get("value")
        values = value if type(value) is list else (value,)
        cost = 1 + len(result["evidence"]) + sum(len(x) // 64 for x in values if type(x) is str)
        if key == "reachability":
            cost += len(result["selectedBlocks"])
        self.reports[point] = result, cost
        self.report_weight += cost
        while self.report_weight > 8192 or len(self.reports) > 1024:
            self.report_weight -= self.reports.popitem(last=False)[1][1]
        return result

    def _evaluate(self, key, file, node, unit):
        if unit.lang == "sql":
            if key == "reachability":
                return _render(key, UNKNOWN, ["no procedural control graph for SQL"])
            from .sql_state import describe
            value = describe(file, node, unit)
            return _render(key, value or self.constant(node, unit.lang), [])
        cache_key = file, unit.node
        if (file, node) in self.failed:
            return self.failed[file, node].result(key, self.typed_stops)
        if cache_key not in self.cache:
            try:
                report = _Analysis(self, file, unit, _Budget())
            except Limit as exc:
                report = _Stopped(str(exc), isinstance(exc, WorkLimit))
            self.unit_weight += min(unit.node.descendant_count, 32_768)
            while self.cache and (len(self.cache) >= 128 or self.unit_weight > 32_768):
                old, _ = self.cache.popitem(last=False)
                self.unit_weight -= min(old[1].descendant_count, 32_768)
            self.cache[cache_key] = report
        analysis = self.cache[cache_key]
        self.cache.move_to_end(cache_key)
        if isinstance(analysis, _Stopped):
            return analysis.result(key, self.typed_stops)
        try:
            analysis.request(self, node)
        except Limit as exc:
            # A partial worklist cannot supply facts to the next selection.
            self.cache.pop(cache_key)
            self.unit_weight -= min(unit.node.descendant_count, 32_768)
            if len(self.failed) >= 512:
                self.failed.popitem(last=False)
            stop = self.failed[file, node] = _Stopped(str(exc), isinstance(exc, WorkLimit))
            return stop.result(key, self.typed_stops)
        if key == "reachability":
            from .reachability import describe
            return describe(analysis, node, self.resolver)
        value, reasons = analysis.query(node)
        if (unit.lang in {"c", "cpp", "rust"} and (reasons or not value.values)
                and self.primitive_context(file, unit.lang)):
            from .native_state import describe
            precise = describe(file, node, unit, evaluator=self.ev, resolver=self.resolver, unit_for=self.unit_for)
            if precise is not None:
                return _render(key, precise, [])
        result = _render(key, value, reasons)
        if key == "state" and result["complete"] and analysis.independent(node, value):
            headers = _headers(file, unit.node)
            if headers and len(result["evidence"]) + len(headers) <= 64:
                result["expressionOnly"] = True
                result["evidence"].extend(headers)
        return result
