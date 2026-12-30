"""Context-sensitive value queries along explicit, direct call strings.

Find incoming calls in one snapshot, then instantiate one path at a time.
A tuple of actual parameters always comes from a single evaluation of a
single call. No combination of values across callers or alternatives is
used as evidence for an exact result.
"""
from __future__ import annotations

from collections import OrderedDict

from . import reachability
from .callers import _key
from .dataflow import _Analysis, _Budget
from .direct_calls import parameters
from .domain import UNKNOWN, Limit, literal
from .predicates import declared, parts, truth
from .scalar import _JS, _NUMBER
from .structure import FUNCTIONS, function_name, position


class _AtCall(_Analysis):
    """Stop at the call itself. Its result is immaterial to its own arguments."""

    stop = None

    def invoke(self, run, node, args, receiver=None):
        if node == self.stop:
            return UNKNOWN
        return super().invoke(run, node, args, receiver)


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _primitive(value):
    return value.exact and value.kind in {"integer", "boolean"} and type(value.values[0]) in {int, bool}


def _site(edge):
    return dict(file=edge.file, **position(edge.site))


def _skip_proof(view, node):
    """Find an enclosing expression whose selected arm cannot be evaluated."""
    current = node
    for _ in range(32):
        parent = current.parent
        if (parent is None or parent == view.ir.node or parent.child_count > 32
                or parent.type.endswith("_statement") or parent.type in {"block", "return_expression"}):
            return None
        guard = None
        if parent.type in {"conditional_expression", "ternary_expression"}:
            if view.ir.lang == "python" and len(ps := parts(parent)) == 5:
                yes, condition, no = ps[::2]
            else:
                condition, yes, no = (parent.child_by_field_name(f)
                                      for f in ("condition", "consequence", "alternative"))
            if current in (yes, no):
                guard, demand = condition, current == yes
        elif parent.type in {"binary_expression", "boolean_operator"}:
            ps = parts(parent)
            if len(ps) == 3 and current == ps[2] and ps[1].type in {"and", "or", "&&", "||"}:
                guard, demand = ps[0], ps[1].type in {"and", "&&"}
        if guard is not None:
            value, reasons = view.query(guard)
            if not reasons and _primitive(value):
                flag = (bool(value.values[0]) if view.ir.lang in _JS or view.ir.lang == "python"
                        else truth(value, view.ir.lang))
                if flag is not None and flag != demand:
                    return guard, value
        current = parent
    return None


def _unconditional_root(unit, site):
    """An eager operand of a single statement, conditional on normal completion.

    Only ordinary arithmetic, parentheses and single-value return wrappers
    are transparent. Never skip a branch, another statement or a short circuit.
    """
    body = unit.node.child_by_field_name("body")
    if body is None or body.descendant_count > 128:
        return False
    current = site
    for _ in range(8):
        if current == body:
            return True
        parent = current.parent
        if parent is not None and parent.type in {"binary_expression", "binary_operator"}:
            op = parent.child_by_field_name("operator")
            if not op or op.type not in {"+", "-", "*", "/", "//", "%", "<<", ">>", ">>>", "&", "|", "^"}:
                return False
            # Java evaluates the left operand first. Its abrupt completion
            # prevents entry into a call in the right operand.
            if unit.lang == "java" and parent.child_by_field_name("left") != current:
                return False
            current = parent
            continue
        if (parent is None or parent.type not in {
                "block", "compound_statement", "statement_block", "statement_list", "return_statement",
                "return_expression", "expression_list", "parenthesized_expression", "expression_statement"}
                or parent.named_child_count != 1 or parent.named_child(0) != current):
            return False
        current = parent
    return False


class Contexts:
    """An answer cache attached to one immutable snapshot and one set of limits."""

    def __init__(self, flow, callers, *, max_depth=6, max_paths=32, max_steps=65_536, max_expansions=128):
        _require(flow.ev is callers.ev and flow.resolver is callers.resolver, "mismatched caller index")
        limits = max_depth, max_paths, max_steps, max_expansions
        _require(all(type(n) is int and n >= 0 for n in limits) and max_depth <= 12 and max_paths <= 128
                 and max_steps <= 262_144 and max_expansions <= 1024, "invalid context limits")
        self.flow, self.callers = flow, callers
        self.depth, self.paths, self.steps, self.expansions = limits
        self.cache, self.weight = OrderedDict(), 0

    def _query(self):
        return _Query(self)

    def describe(self, file, node, unit):
        key = file, node, unit.node
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key][0]
        query = self._query()
        try:
            _require(unit.node.type in FUNCTIONS and unit.lang != "sql", "requires a supported function")
            _require(self.flow.ev.exact_node(file, *node.byte_range) == node, "outside query snapshot")
            query.graph = self.callers.index(unit.lang)
            query.visit(file, unit, (), frozenset())
        except (ValueError, RecursionError) as exc:
            query.reasons.add(str(exc) if isinstance(exc, ValueError) else "caller nesting limit exceeded")
        report = query.result(file, node, unit)
        weight = 1 + len(report["evidence"]) + sum(2 + len(r["calls"]) for r in report["contexts"])
        self.cache[key] = report, weight
        self.weight += weight
        while len(self.cache) > 128 or self.weight > 4096:
            self.weight -= self.cache.popitem(last=False)[1][1]
        return report


class _Query:
    def __init__(self, owner):
        self.flow, self.limits = owner.flow, owner
        self.graph = None
        self.steps, self.expansions = owner.steps, owner.expansions
        self.reasons, self.proof, self.trails, self.rows = set(), {}, [], []

    def charge(self, amount):
        self.steps -= amount
        if self.steps < 0:
            raise Limit("context work limit exceeded")

    def note(self, file, role, node):
        if (file, role, node) not in self.proof:
            if len(self.proof) >= 192:
                raise Limit("context evidence limit exceeded")
            self.proof[file, role, node] = dict(file=file, role=role, **position(node))

    def end(self, trail, problem=None):
        if len(self.trails) >= self.limits.paths:
            raise Limit("context path limit exceeded")
        self.trails.append((trail, problem))

    def visit(self, file, unit, trail, active):
        self.charge(1)
        current = file, unit.node
        if current in active:
            return self.end(trail, "recursive caller chain")
        if unit.node.type not in FUNCTIONS:
            return self.end(trail, "caller outside a supported function")
        try:
            formals = parameters(unit.node, unit.lang)
        except ValueError:
            return self.end(trail, "unsupported caller signature")
        if trail and not formals:
            # Entry means a conditional invocation of the outermost
            # parameterless caller, not a proof that a program calls it.
            return self.end(trail)
        name = _key(function_name(unit.node, unit.lang), unit.lang)
        if self.graph.unresolved.get(name) or self.graph.unresolved.get(None):
            self.reasons.add("unresolved direct caller candidate")
        incoming = self.graph.calls.get(current, ())
        if not incoming:
            if trail:
                return self.end(trail, "open caller parameters")
            self.reasons.add("no resolved caller in snapshot")
            return
        if len(trail) >= self.limits.depth:
            self.reasons.add("context depth limit exceeded")
            return
        for edge in incoming:
            self.charge(1)
            _require(edge.target.params == formals and len(formals) == len(edge.target.arguments),
                     "caller signature disagreement")
            parent = self.flow.unit_for(edge.owner, self.flow.ev.language_of(edge.file))
            self.visit(edge.file, parent, trail + (edge,), active | {current})

    def _view(self, file, unit, node, bindings, call):
        view = _AtCall(self.flow, file, unit, _Budget(), args=bindings)
        _require(not view.reasons, "incomplete parameterized data flow")
        _require(not view.cycles, "cyclic local context")
        if call:
            view.stop = node
        view.request(self.flow, node)
        return view

    def at(self, file, unit, node, bindings, *, call=False):
        self.charge(1 + unit.node.descendant_count)
        _require(unit.node.descendant_count <= 4096 and len(unit.ir.code) <= 128, "context unit limit exceeded")
        _require(set(unit.ir.params) == bindings.keys(), "open caller parameters")
        self.note(file, "function", unit.node)
        self.note(file, "call" if call else "selection", node)
        view = self._view(file, unit, node, bindings, call)
        self.expansions -= 1
        for cost, calls in view.costs.values():
            self.charge(cost)
            self.expansions -= calls
        if self.expansions < 0:
            raise Limit("context expansion limit exceeded")
        if unit.lang == "java":
            # The normal-flow interpreter deliberately overapproximates
            # exceptional exits. Do not claim an observation past a known
            # zero divisor. A possible alternate path remains unresolved.
            for block, row in view.observed.items():
                if not block:
                    continue
                self.charge(len(row))
                for expr in row:
                    if expr.type != "binary_expression" or expr.end_byte > node.start_byte:
                        continue
                    op = expr.child_by_field_name("operator")
                    if op and op.type in {"/","%"}:
                        divisor = row.get(expr.child_by_field_name("right"))
                        _require(not divisor or divisor.kind != "integer" or divisor.values != (0,),
                                 "earlier arithmetic may prevent entry")
        observed = any(b and node in row for b, row in view.observed.items())
        if not observed or unit.lang in _JS or unit.lang == "python":
            if proof := _skip_proof(view, node):
                guard, value = proof
                self.note(file, "skipped operand", guard)
                self.origins(value)
                return None
        # A recorded value witnesses abstract evaluation. Only absent
        # expressions need a second walk over the boundary of excluded blocks.
        if observed:
            return view
        reach = reachability.describe(view, node)
        _require(reach["complete"] and reach.get("mayReach") is not None,
                 "incomplete context reachability")
        if not reach["mayReach"]:
            for info in reach["evidence"]:
                span = info["byteOffset"]
                source = self.flow.ev.exact_node(info["file"], span["start"], span["end"])
                if source is not None:
                    self.note(info["file"], info["role"], source)
            return None
        _require(reach["expressionObserved"], "context expression not observed")
        return view

    def origins(self, value):
        for step in sorted(value.steps, key=lambda s: (s.file, s.node.start_byte, s.node.end_byte, s.role)):
            self.note(step.file, step.role, step.node)

    def value(self, view, node):
        value, reasons = view.query(node)
        _require(not reasons and _primitive(value), "no exact primitive value in this context")
        self.origins(value)
        return value.values[0]

    def constants(self, unit, edge):
        # No ordinary or library call is interpreted in this fast path.
        if not _unconditional_root(unit, edge.site) or not self.flow.primitive_context(edge.file, unit.lang):
            return None
        terms = edge.target.arguments
        if not all(t.type in _NUMBER or t.type in {"true", "false", "boolean_literal"} for t in terms):
            return None
        c_bool = (lambda key: self.flow.ev._c_bool_context(edge.file, key)) if unit.lang == "c" else None
        constants = tuple(self.flow.constant(node, unit.lang, c_bool) for node in terms)
        if not all(_primitive(v) for v in constants):
            return None
        self.charge(unit.node.descendant_count)
        self.note(edge.file, "function", unit.node)
        self.note(edge.file, "call", edge.site)
        return tuple(v.values[0] for v in constants)

    def parameter_type(self, formal, lang, c_bool):
        return declared(formal, lang, c_bool=c_bool)

    def bind(self, edge, view, constants):
        values = {}
        lang = self.flow.ev.language_of(edge.target.file)
        for i, (formal, actual) in enumerate(zip(edge.target.params, edge.target.arguments, strict=True)):
            self.charge(1)
            self.note(edge.file, "argument", actual)
            self.note(edge.target.file, "formal", formal)
            value = constants[i] if constants is not None else self.value(view, actual)
            c_bool = (lambda key: self.flow.ev._c_bool_context(edge.target.file, key)) if lang == "c" else None
            storage = self.parameter_type(formal, lang, c_bool)
            if lang in {"c", "cpp"}:
                if storage == "boolean":
                    value = bool(value)
                elif storage == "integer":
                    value = int(value)
            _require(storage == "dynamic" or storage == ("boolean" if type(value) is bool else "integer"),
                     "unproven parameter conversion")
            values[formal] = literal(value)
        return values

    def observe(self, trail, file, node, unit):
        bindings = {}
        for edge in reversed(trail):
            parent = self.flow.unit_for(edge.owner, self.flow.ev.language_of(edge.file))
            view = None
            constants = None if bindings else self.constants(parent, edge)
            if constants is None:
                view = self.at(edge.file, parent, edge.site, bindings, call=True)
                if view is None:
                    return dict(mayReach=False)
            bindings = self.bind(edge, view, constants)
        view = self.at(file, unit, node, bindings)
        if view is None:
            return dict(mayReach=False)
        return dict(mayReach=True, value=self.value(view, node))

    def result(self, file, node, unit):
        for trail, problem in self.trails:
            entry = dict(calls=[_site(edge) for edge in trail], complete=False, reasons=[], mayReach=None)
            try:
                if problem:
                    raise ValueError(problem)
                entry.update(self.observe(trail, file, node, unit), complete=True)
            except (ValueError, RecursionError) as exc:
                error = str(exc) if isinstance(exc, ValueError) else "context nesting limit exceeded"
                self.reasons.add(error)
                entry["reasons"] = [error]
                if isinstance(exc, Limit):
                    self.rows.append(entry)
                    break
            self.rows.append(entry)
        return dict(kind="call-contexts", scope="snapshot-direct", **position(node),
                    complete=bool(self.rows) and not self.reasons, reasons=sorted(self.reasons),
                    contexts=self.rows, evidence=list(self.proof.values()),
                    limitations=["explicit direct calls only", "conditional on invoking the outer caller",
                                 "normal local flow, primitive arguments only"])
