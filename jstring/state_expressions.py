"""Interpret a selected unit's expressions under one incoming abstract state."""
from __future__ import annotations

from . import object_syntax as syntax
from .direct_calls import Unresolved, arguments
from .domain import UNKNOWN, Step, WorkLimit, binary, evidence, join, literal
from .predicates import JAVA_STORAGE, _BINARY, _NOT, assume, condition_node, converted, java_var_integer_storage, parts, truth
from .scalar import _JS, _NUMBER, scalar
from .state_objects import Objects

_CALLS = {"call", "method_invocation", "call_expression"}
_LITERALS = _NUMBER | {"string", "string_literal", "interpreted_string_literal", "true", "false",
                       "boolean_literal", "none", "null", "nil", "null_literal"}
_NAMES = {"identifier", "shorthand_property_identifier", "shorthand_field_identifier"}


def _operator(target):
    node = target.parent
    if node.type == "expression_list":
        node = node.parent
    op = node.child_by_field_name("operator")
    if op:
        return op.type
    return next((c.type for c in node.children if c.type in {
        "+=", "-=", "*=", "/=", "//=", "%=", "++", "--",
    }), "")


class Interpreter(Objects):
    assume = staticmethod(assume)

    def __init__(self, flow, block, frame):
        self.flow, self.block, self.frame = flow, block, frame
        self.lang, self.file = flow.ir.lang, flow.file
        self.repeated = flow.repeated or block in flow.cycles
        self.observed = {}
        self.constants = None
        self.depth = 0
        self.test = UNKNOWN

    def record(self, node, value):
        if self.flow.capture:
            self.observed[node] = value.via(self.frame.guards)
        return value

    def opaque(self, node, reason="unknown-effect"):
        step = Step(self.file, node, reason)
        self.frame.forget(self.lang, {step})
        self.flow.opaque.add(node)
        return UNKNOWN.via({step})

    def walk(self, node):
        self.flow.budget.spend()
        self.depth += 1
        if self.depth > 32 or node.child_count > 256 or node.end_byte - node.start_byte > 16384:
            raise WorkLimit("data-flow expression limit exceeded")
        try:
            return self.record(node, self._eval(node))
        finally:
            self.depth -= 1

    def _eval(self, node):
        kind = node.type
        if kind in _NAMES:
            slot = self.flow.ir.bindings.declaration(node)
            if slot is None and self.lang == "java":
                solver = self.flow.owner
                expr = solver.ev.java_symbols.primitive_literal(self.flow.ir.node, node)
                if expr is not None:
                    value = solver.constant(expr, self.lang).via({Step(self.file, expr, "field")})
                    if value.exact:
                        # Only immutable, resolved inputs may be reapplied to
                        # a branch edge. Keep these even inside a callee.
                        if self.constants is None:
                            self.constants = {}
                        self.constants[node] = value
                    return value
            return self.frame.env.get(slot, UNKNOWN)
        if kind in _LITERALS:
            return self.flow.owner.constant(node, self.lang, self.flow.c_bool)
        if kind == "cast_expression" and self.lang == "java":
            target = node.child_by_field_name("type")
            operand = node.child_by_field_name("value")
            if target and target.type in {"type_identifier", "scoped_type_identifier"} and operand:
                # Conditional on normal continuation, a reference cast preserves
                # identity. The destination slot still uses the written type.
                value = self.walk(operand)
                if value.kind in {"reference", "null"}:
                    return value.via({Step(self.file, node, "reference cast")})
                return UNKNOWN.via(value.steps)
            if target and target.type == "integral_type" and operand:
                # Observe the read and apply any effects before conversion. Only
                # propagate a proven int identity; narrower types also affect
                # later compound updates to inferred locals.
                value = self.walk(operand)
                if (target.text == b"int" and value.kind == "integer"
                        and value.lower is not None and value.upper is not None
                        and -(1 << 31) <= value.lower <= value.upper < (1 << 31)):
                    return value
                return UNKNOWN.via(value.steps)
        if kind in {"parenthesized_expression", "literal_element", "expression_list", "condition_clause",
                    "as_expression", "non_null_expression", "satisfies_expression", "type_assertion"}:
            value = condition_node(node)
            if value != node:
                return self.walk(value)
        if syntax.fresh(node, self.lang):
            return self.allocate(node)
        if kind in _CALLS:
            return self.call(node)
        if (access := syntax.access(node, self.lang)) is not None:
            return self.read(*self.location(node, access))
        if kind in _BINARY:
            ps = parts(node)
            if len(ps) == 3:
                left, op, right = ps[0], ps[1].type, ps[2]
                value = self.walk(left)
                if op in {"&&", "and", "||", "or", "??"}:
                    return self.logical(left, value, op, right)
                other = self.walk(right)
                return binary(op, value, other, self.lang)
        if kind in _NOT:
            ps = parts(node)
            if len(ps) == 2:
                op, value = ps[0].type, self.walk(ps[1])
                if op in {"!", "not"} and (flag := truth(value, self.lang)) is not None:
                    return literal(int(not flag) if self.lang == "c" else not flag).via(value.steps)
                if op == "-" and value.kind in {"integer", "float"}:
                    return binary("*", literal(-1), value, self.lang)
                if op == "+" and value.kind in {"integer", "float"}:
                    return value
                return UNKNOWN.via(value.steps)
        if kind in {"ternary_expression", "conditional_expression"}:
            return self.choice(node)
        if kind in {"switch_label", "case", "default", "for", "loop"}:
            return UNKNOWN
        # Only call the closed constant evaluator for a non-trivial expression
        # when no child can transfer control to a call or an overloaded update.
        if kind in {"array_expression", "block", "else_clause", "index_expression"}:
            item = scalar(node, self.lang)
            if item["complete"] and item["kind"] not in {"array", "object"}:
                return literal(item["value"])
        return self.opaque(node)

    def call(self, node):
        try:
            actuals = arguments(node, self.lang)
        except Unresolved:
            return self.opaque(node, "unresolved-call")
        base = syntax.receiver(node, self.lang)
        fn = node.child_by_field_name("function")
        if fn and fn.type in {"call", "call_expression", "subscript", "subscript_expression", "index_expression"}:
            # Evaluate the callee expression before its arguments. A factory or
            # computed key can mutate a previously tracked container.
            self.walk(fn)
            base = None
        elif fn and not base and fn.type not in {"identifier", "scoped_identifier", "qualified_identifier"}:
            self.opaque(fn)
        receiver = self.walk(base) if base else None
        args = tuple(self.walk(arg) for arg in actuals)
        item = self.container(node, receiver, args)
        if item is not None:
            return item
        return self.flow.invoke(self, node, args, receiver)

    def unresolved(self, node, args, receiver):
        return self.opaque(node, "unresolved-call")

    def _arm(self, condition, yes, frame, steps):
        self.frame = frame.copy()
        self.frame.guards = evidence(self.frame.guards, steps, {Step(self.file, condition, "guard")})
        return self.assume(condition, yes, self.frame, self.flow.ir,
                           c_bool=self.flow.c_bool, constants=self.constants)

    def logical(self, left, value, op, right):
        known = truth(value, self.lang)
        if op == "??":
            stop = None if value.nullness == "maybe" else value.nullness != "null"
            if value.nullness == "non-null" and value.kind == "unknown":
                stop = None  # In ECMAScript, undefined is also nullish.
        else:
            stop = None if known is None else known == (op in {"||", "or"})
        if stop:
            if self.lang in {"c", "cpp"}:
                return literal(int(known) if self.lang == "c" else known).via(value.steps)
            return value
        first = self.frame
        if op != "??" and not self._arm(left, op in {"&&", "and"}, first, value.steps):
            self.frame = first
            return value
        if op == "??":
            self.frame = first.copy()
        other = self.walk(right)
        if stop is None:
            self.frame = first.merged(self.frame)
            # Unmodeled truthiness may yield either operand in JS/Python.
            if self.lang in _JS | {"python"}:
                return join(value, other)
            return UNKNOWN.via(value.steps, other.steps)
        if self.lang in {"c", "cpp"}:
            known = truth(other, self.lang)
            result = literal(int(known) if self.lang == "c" else known) if known is not None else UNKNOWN
            return result.via(value.steps, other.steps)
        return other.via(value.steps)

    def choice(self, node):
        if self.lang == "python" and len(ps := parts(node)) == 5:
            yes, cond, no = ps[::2]
        else:
            cond, yes, no = (node.child_by_field_name(k) for k in ("condition", "consequence", "alternative"))
        if not cond or not yes or not no:
            return self.opaque(node)
        value = self.walk(cond)
        take = truth(value, self.lang)
        before = self.frame
        paths = []
        for flag, expr in ((True, yes), (False, no)):
            if (take is None or take == flag) and self._arm(cond, flag, before, value.steps):
                item = self.walk(expr)
                paths.append((self.frame, item.via(self.frame.guards)))
        if not paths:
            self.frame = before
            return UNKNOWN
        self.frame, result = paths[0]
        if len(paths) == 2:
            self.frame = self.frame.merged(paths[1][0])
            result = join(result, paths[1][1])
        elif self.lang in {"java", "c", "cpp"} and take is not None:
            # The unchosen arm may still change the expression's static type.
            if not self._compatible_arm(no if take else yes, result.kind):
                return UNKNOWN.via(result.steps)
        return result

    def _compatible_arm(self, expr, kind):
        other = self.flow.owner.resolver.types.describe(self.file, expr)
        return other["complete"] and other["kind"] == kind

    def _compound(self, op, current, value, slot, location):
        if op in {"++", "--"}:
            return binary(op[0], current, literal(1), self.lang)
        if op in {"+=", "-=", "*=", "/=", "%=", "//="}:
            return binary(op[:-1], current, value, self.lang)
        return UNKNOWN

    def transfer(self, ins):
        self.flow.budget.spend()
        a, slot = ins.action, ins.slot
        if a.kind in {"iterate", "catch"}:
            if slot:
                self.frame.env[slot] = UNKNOWN
                self.record(a.target, UNKNOWN)
            return
        if a.kind == "test":
            self.test = self.walk(a.value)
            return
        location = None
        current = self.frame.env.get(slot, UNKNOWN)
        if a.kind == "store":
            access = syntax.access(a.target, self.lang)
            if access is None:
                self.opaque(a.target)
                return
            # Python evaluates a plain assignment's RHS before computing its target.
            if self.lang != "python" or a.compound:
                location = self.location(a.target, access)
                current = self.read(*location)
        if ins.conditional:
            self.opaque(ins.region)
            if slot:
                self.frame.env[slot] = UNKNOWN
            return
        value = self.walk(a.value) if a.value is not None else UNKNOWN
        if a.kind == "return" or a.kind == "expr" and self.flow.implicit_return(self.block, a.value):
            self.frame.result = value.via(self.frame.guards, {Step(self.file, ins.region, "return")})
            return
        if a.kind not in {"bind", "store", "invalidate"}:
            return
        if a.compound:
            if self.lang == "python" and (current.ref is not None or current.kind == "unknown"):
                # Python in-place operations can mutate a list through any alias.
                self.frame.forget(self.lang, {Step(self.file, ins.region, "in-place-update")})
            value = self._compound(_operator(a.target), current, value, slot, location)
        role = "field-write" if a.kind == "store" else "definition"
        value = value.via(self.frame.guards, {Step(self.file, ins.region, role)})
        if a.kind == "store":
            if location is None:
                location = self.location(a.target, access)
            value = self.store(*location, value)
        elif slot is not None:
            if a.value is not None or a.compound:
                storage = self.flow.storage[slot]
                if a.compound and self.lang == "java" and storage == "infer" and current.kind == "integer":
                    storage = java_var_integer_storage(slot, self.flow.ir.bindings, self.flow.storage)
                if a.compound and storage in JAVA_STORAGE:
                    from .integer_storage import store
                    value = store(value, storage, wrap=True)
                else:
                    value = converted(value, storage)
            self.frame.env[slot] = value
        self.record(a.target, value)
