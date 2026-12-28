"""Concrete integers in the closed, straight-line native alias subset.

Reuse storage identities and the validation of every statement from native_alias.
A helper is interpreted at its call site with its actual input values. Only a
known, written formal object can carry a value back to its caller.
"""
from __future__ import annotations

from weakref import ref

from tree_sitter import Node

from .alias_state import Limit as AliasLimit
from .aliases import _Budget
from .direct_calls import Unresolved
from .domain import Datum, Limit, Step, binary, evidence, literal
from .native_alias import _BORROWS, _INDIRECT, _Locals, _one, _operator
from .native_effects import check, signature
from .object_syntax import unwrap
from .scalar import _Unknown, _number


class _Context:
    """One input-sensitive expansion budget, shared by all helper invocations."""
    max_calls = 32
    max_steps = 1024

    def __init__(self, file, resolver, unit_for):
        self.file, self.resolver, self.unit_for = file, resolver, unit_for
        self.budget = _Budget(self)
        self.stack = []

    def visit(self, unit, args=None):
        check(len(self.stack) < 6 and unit.node not in self.stack)
        self.budget.charge(nodes=unit.node.descendant_count)
        self.stack.append(unit.node)
        try:
            return _State(unit, self, args)
        finally:
            self.stack.pop()


class _State(_Locals):
    def __init__(self, unit, context, args):
        self.root, self.args = unit.node, args
        self.integer = b"i32" if unit.lang == "rust" else b"int"
        self.values = {}            # storage id -> Datum, or None before initialization
        self.paths = {}             # variable id -> evidence for the current binding
        self.live = {}              # storage id -> usable Rust borrow ids
        self.observed = {}
        self.has_alias = False
        # The shared syntax unwrapping also handles casts in other languages.
        # Here a conversion can change both pointee type and integer range.
        if unit.lang != "rust":
            pending = [unit.node]
            while pending:
                part = pending.pop()
                check(part.type not in {"cast_expression", "attribute_declaration", "attribute_specifier"})
                if part.type == "type_qualifier":
                    check(part.text == b"const")
                if part.named_child_count:
                    pending.extend(part.named_children)
        super().__init__(unit, context)

    def _step(self, node, last, expansion):
        self.statement = _one(node) if node.type == "expression_statement" and node.named_child_count else node
        super()._step(node, last, expansion)

    def _access(self, var, write=False):
        obj = self._object(var)
        if self.lang == "rust":
            live = self.live.setdefault(obj, set())
            if var.kind in _BORROWS:
                check(var.id in live)
            else:
                # A direct read ends an exclusive borrow. A direct write
                # ends all borrows. Never revive an earlier invalidated path.
                if write or any(v.kind == "borrow_mut" and v.id in live for v in self.variables.values()):
                    live.clear()
        return obj

    def _alias(self, var, source):
        self.has_alias = True
        obj = self._access(source, var.kind == "borrow_mut")
        if self.lang == "rust":
            if source.kind == "borrow_mut" or var.kind == "borrow_mut":
                self.live[obj].clear()
            self.live[obj].add(var.id)
        self.paths[var.id] = evidence(self.paths[source.id], {Step(self.file, self.statement, "alias")})

    def _value(self, node):
        expr = unwrap(node)
        if expr.type in {"number_literal", "integer_literal"}:
            check(expr.end_byte - expr.start_byte <= 80)
            token = expr.text.decode()
            if self.lang == "rust":
                token = token.removesuffix("i32")
            number = _number(token, self.lang)
            check(type(number) is int)
            value = literal(number)
        else:
            var = self._place(expr)
            value = self.values[self._access(var)]
            check(value is not None)
            value = value.via(self.paths[var.id])
        self.observed[node] = self.observed[expr] = value
        return value

    def _add(self, decl, kind, source=None, *, parameter=False, **kwargs):
        super()._add(decl, kind, source, parameter=parameter, **kwargs)
        var = self._lookup(decl)
        check(var.typ == self.integer)
        if parameter:
            check(self.args is not None or kind == "local")  # No external pointees.
            self.values[var.id] = self.args[var.id] if self.args is not None else None
            self.paths[var.id] = {Step(self.file, decl, "parameter")}
            if kind in _BORROWS:
                self.live[var.id] = {var.id}
        elif kind == "local":
            parent = decl.parent
            initial = (parent.child_by_field_name("value")
                       if parent.type in {"init_declarator", "let_declaration"} else None)
            self.paths[var.id] = {Step(self.file, decl, "definition")}
            obj = self._object(var)
            self.values[obj] = None
            if initial is not None:
                value = self._value(initial).via({Step(self.file, parent, "definition")})
                self.values[obj] = self.observed[decl] = value
        elif source is not None:
            self._alias(var, source)

    def _write(self, target, value, plain):
        if target.type == "identifier" and (var := self._lookup(target)).kind in _INDIRECT:
            check(value is not None and plain)
            source = self._pointer(value) if var.kind == "pointer" else self._borrow(value)[1]
            if var.kind in _BORROWS:
                self.live[self._object(var)].discard(var.id)
            super()._write(target, value, plain)
            self._alias(var, source)
            return
        via = self._place(target)
        super()._write(target, value, plain)
        right = self._value(value) if value is not None else literal(1)
        obj = self._access(via, write=True)
        if not plain:
            op = _operator(self.statement)
            check(op in {"++", "--", "+=", "-=", "*="} and self.values[obj] is not None)
            right = binary(op[0], self.values[obj], right, self.lang)
            check(right.exact and right.kind == "integer")
        result = right.via(self.paths[via.id], {Step(self.file, self.statement, "write")})
        self.values[obj] = self.observed[target] = result

    def _return(self, value):
        super()._return(value)
        typ = self.root.child_by_field_name("return_type" if self.lang == "rust" else "type")
        check(typ is not None and typ.text == self.integer)
        self.observed[self.root] = self._value(value).via({Step(self.file, self.statement, "return")})

    def _call(self, node, expansion):
        expansion.budget.charge(calls=1)
        target = expansion.resolver.resolve(self.file, node)
        check(target.file == self.file)
        formals = signature(target.unit, self.lang)
        check(len(formals) == len(target.arguments))
        actual, objects, scalar_reads = [], {}, set()
        for i, (formal, arg) in enumerate(zip(formals, target.arguments, strict=True)):
            expr = unwrap(arg)
            if formal.kind == "local":
                actual.append(self._value(arg))
                if self.lang == "rust" and expr.type != "integer_literal":
                    scalar_reads.add(self._object(self._place(expr)))
                continue
            var = self._actual(formal, expr)
            obj = self._access(var, write=not formal.readonly)
            check(obj not in objects)  # No overlapping formal objects.
            objects[obj] = i, var
            value = self.values[obj]
            actual.append(None if value is None else value.via(self.paths[var.id]))
        check(not scalar_reads.intersection(objects))
        self.has_alias |= bool(objects)
        callee = expansion.visit(expansion.unit_for(target.unit, self.lang), actual)
        check(callee.void)
        path = {Step(self.file, node, "call"), Step(self.file, target.unit, "callee")}
        for obj, (index, var) in objects.items():
            if index in callee.writes:
                value = callee.values[index]
                check(value is not None)
                self.values[obj] = value.via(self.paths[var.id], path)
                if obj in self.shared:
                    self.writes.add(obj)


def describe(file: str, node: Node, unit, *, evaluator, resolver, unit_for) -> Datum | None:
    """Return an exact observed scalar, or decline the entire unsupported body."""
    if unit.lang not in {"c", "cpp", "rust"} or resolver.ev is not evaluator:
        return None
    cached = getattr(unit, "_native_state", None)
    if cached is None or cached[0] != file or cached[1]() is not resolver:
        if evaluator.exact_node(file, *unit.node.byte_range) != unit.node:
            return None
        try:
            state = _Context(file, resolver, unit_for).visit(unit)
            observed = state.observed if state.has_alias else {}
        except (Unresolved, AliasLimit, Limit, _Unknown):
            observed = {}
        cached = unit._native_state = (file, ref(resolver), observed)
    return cached[2].get(node)
