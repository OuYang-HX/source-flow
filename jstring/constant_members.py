"""Opt-in scalar evaluator for a well-typed Java class.

Use after local_assertions._scope. Pass operands(expr) every target expression
(including skipped branches) during statement validation, then use the normal
signature and mode traversal. The caller supplies one shared work allowance.
Assumes java.lang.String and normal completion of class initialization.
With declared_members enabled, instance reads assume a fully initialized
receiver. Nonvirtual mode also permits this in instance helpers.
"""
from dataclasses import dataclass

from .assertion_paths import _ordinary
from .finite_literal import string_token
from .guard_values import expect
from .guards import _constant, _merge, _partition, _strip
from .local_assertions import _Scalars, _bound
from .model import children
from .predicates import declared, parts

_TYPES = {b"int": int, b"boolean": bool, b"String": str}
_ACCESS = {"private", "protected", "public"}
_LOCAL = {"integer": int, "boolean": bool, "string": str}
_SHAPE = "unsupported Java constant member scope"


def _text(value):
    """JLS 5.1.11, limited to the four modeled scalar values."""
    if value is None:
        return "null"
    if type(value) is bool:
        return "true" if value else "false"
    expect(type(value) in (int, str), _SHAPE)
    return str(value)


def _name(node):
    expect(node and node.type == "identifier" and len(node.text) <= 64
           and node.text.isascii() and node.text.decode().isidentifier(), _SHAPE)
    return node.text


@dataclass(frozen=True)
class _Member:
    declaration: object
    result: type
    expression: object
    parameters: tuple | None  # None for fields, otherwise (slot, type) pairs
    instance: bool = False


class MemberScalars(_Scalars):
    java_int = False
    nonvirtual = False

    def __init__(self, file, unit, flow, *, budget=32768, max_depth=24, declared_members=False):
        super().__init__(file, unit, flow)
        _bound(type(budget) is int and budget > 0 and type(max_depth) is int
               and 0 < max_depth <= 32, "invalid member limits")
        _bound(type(declared_members) is bool, "invalid declared_members flag")
        self.declared_members = declared_members
        self.remaining = min(self.remaining, budget)
        self.max_depth = max_depth
        fn = unit.node
        root = flow.ev.root_of(file)
        expect(unit.lang == "java" and fn.type == "method_declaration" and root
               and root.type == "program" and not root.has_error, _SHAPE)
        _bound(root.end_byte <= 65536 and root.descendant_count <= 4096, "member source limit")
        self.spend(root.descendant_count)
        cls = fn.parent.parent
        expect(cls.type == "class_declaration" and cls.parent == root and b"\\u" not in root.text, _SHAPE)
        for header in children(root):
            if header == cls or header.type == "package_declaration":
                continue
            expect(header.type == "import_declaration" and
                   not any(t.type == "static" for t in parts(header)), _SHAPE)
            path = children(header)[0].text
            expect(not path.endswith(b".String") or path == b"java.lang.String", _SHAPE)
        # Only definitions in this top-level class can be used. No name is
        # ever resolved through a superclass, interface, package or import.
        shape = ["identifier"]
        shape.extend(t.type for t in children(cls) if t.type in {"superclass", "super_interfaces"})
        owner_mods = _ordinary(cls, [*shape, "class_body"], {"public", "final"})
        self.final_owner = "final" in owner_mods
        self.plain_owner = len(shape) == 1
        if self.nonvirtual:
            # The root traversal was charged above. Exclude other receiver
            # scopes even in declarations outside the selected method.
            expect(declared_members, _SHAPE)
            pending = children(fn.parent)
            while pending:
                item = pending.pop()
                expect(item.type not in {"class_body", "interface_body", "enum_body",
                                         "annotation_type_body"}, _SHAPE)
                pending.extend(children(item))
        self.owner = _name(cls.child_by_field_name("name"))
        expect(self.owner != b"String", _SHAPE)
        signature = ["void_type", "identifier", "formal_parameters"]
        if any(t.type == "throws" for t in children(fn)):
            signature.append("throws")
        modifiers = _ordinary(fn, [*signature, "block"], _ACCESS | {"static", "final"})
        self.instance_method = declared_members and "static" not in modifiers
        if declared_members:
            expect(len(_ACCESS.intersection(modifiers)) <= 1, _SHAPE)
        self._value_tables()
        self.names = {self.owner, _name(fn.child_by_field_name("name"))}
        self.declarations = {}
        for item in children(fn.parent):
            if item == fn:
                continue
            if item.type == "method_declaration":
                slots = [item]
            else:
                expect(item.type == "field_declaration", _SHAPE)
                slots = [d for d in children(item) if d.type == "variable_declarator"]
            for slot in slots:
                name = _name(slot.child_by_field_name("name"))
                expect(name not in self.names, "ambiguous Java member")
                self.names.add(name)
                self.declarations[name] = item
        for slot, *_ in unit.bindings.locals_in_order():
            expect(_name(slot) not in self.names, "local shadows Java member")
        for param in children(fn.child_by_field_name("parameters")):
            expect(_name(param.child_by_field_name("name")) not in self.names, "parameter shadows Java member")

    def _value_tables(self):
        self.members = {}
        self.reads = {}
        self.calls = {}
        self.binary = {}
        self.branches = {}
        self.concatenations = {}
        self.constants = {}
        self._dependencies = {}
        self._fold_reads = None

    def _resolve(self, name):
        expect(name in self.declarations, "unknown Java member")
        if name not in self.members:
            member = self._member(self.declarations[name])
            params = member.parameters or ()
            scope = {_name(slot) for slot, _ in params}
            expect(len(scope) == len(params) and self.names.isdisjoint(scope), "ambiguous helper parameter")
            self.members[name] = member
        return self.members[name]

    def _modifiers(self, item, shape, required):
        if not self.declared_members:
            expect(set(_ordinary(item, shape, required)) == required, _SHAPE)
            return required
        mods = set(_ordinary(item, shape, _ACCESS | {"static", "final"}))
        expect(len(_ACCESS & mods) <= 1, _SHAPE)
        return mods

    def _member(self, item):
        kind = item.child_by_field_name("type")
        expect(kind and kind.text in _TYPES, _SHAPE)
        result = _TYPES[kind.text]
        if item.type == "field_declaration":
            required = {"private", "static", "final"}
            mods = self._modifiers(item, [kind.type, "variable_declarator"], required)
            expect("final" in mods, _SHAPE)
            decl = item.child_by_field_name("declarator")
            value = decl.child_by_field_name("value")
            expect(value and len(children(decl)) == 2, _SHAPE)
            return _Member(item, result, value, None, "static" not in mods)
        expect(item.type == "method_declaration" and result in (bool, int), _SHAPE)
        required = {"private", "static"}
        shape = [kind.type, "identifier", "formal_parameters", "block"]
        mods = self._modifiers(item, shape, required)
        instance = "static" not in mods
        if instance:
            expect(self.nonvirtual and self.plain_owner and
                   (self.final_owner or mods & {"private", "final"}), _SHAPE)
            # Even a plain class inherits overload candidates from Object.
            expect(_name(item.child_by_field_name("name")) not in {
                b"clone", b"equals", b"finalize", b"getClass", b"hashCode",
                b"notify", b"notifyAll", b"toString", b"wait"}, _SHAPE)
        body = children(item.child_by_field_name("body"))
        expect(len(body) == 1 and body[0].type == "return_statement" and len(children(body[0])) == 1, _SHAPE)
        params = []
        for param in children(item.child_by_field_name("parameters")):
            typ = param.child_by_field_name("type")
            expect(param.type == "formal_parameter" and typ and typ.text in (b"boolean", b"int"), _SHAPE)
            _ordinary(param, [typ.type, "identifier"], {"final"})
            params.append((param.child_by_field_name("name"), _TYPES[typ.text]))
        _bound(len(params) <= 8, "helper parameter limit")
        return _Member(item, result, children(body[0])[0], tuple(params), instance)

    def operands(self, expr):
        # Check node identity too: independent parses can have equal byte ranges.
        current = expr
        for _ in range(96):
            self.spend()
            expect(current and current.type not in {"lambda_expression", "class_body"}, _SHAPE)
            if current.type == "method_declaration":
                expect(current == self.unit.node, "expression outside selected method")
                break
            current = current.parent
        else:
            _bound(False, "member scope depth limit")
        return self._check(expr, {}, (), 0)

    def _check(self, expr, scope, stack, depth):
        self.spend()
        _bound(depth <= self.max_depth and expr.child_count <= 16, "member expression limit")
        kind = expr.type

        def check(child):
            return self._check(child, scope, stack, depth + 1)

        if kind == "parenthesized_expression":
            return check(children(expr)[0])
        if kind in {"true", "false"}:
            return bool
        if kind == "string_literal":
            if expr not in self.literals:
                self.literals[expr] = string_token(expr)
            return str
        if kind == "null_literal" and not stack:
            return type(None)
        if kind == "ternary_expression":
            guard, left, right = (expr.child_by_field_name(k) for k in ("condition", "consequence", "alternative"))
            expect(guard and left and right and check(guard) is bool, _SHAPE)
            a, b = check(left), check(right)
            if {a, b} == {str, type(None)}:
                a = b = str
            expect(a is b and a in (int, bool, str), _SHAPE)
            self.branches[expr] = guard, left, right
            return a
        if kind in {"decimal_integer_literal", "binary_integer_literal", "octal_integer_literal",
                    "hex_integer_literal"}:
            expect(not expr.text.endswith((b"l", b"L")), "expected a Java int literal")
            self.evaluate(expr, {}, 1)
            return int
        if kind == "unary_expression":
            op, term = parts(expr)
            typ = check(term)
            expect(op.type == "!" and typ is bool or op.type in {"+", "-"} and typ is int, _SHAPE)
            return typ
        if kind == "binary_expression":
            left, op, right = parts(expr)
            a, b = check(left), check(right)
            if op.type != "+" or str not in (a, b):
                self.binary[expr] = left, op.type, right
            if op.type in {"==", "!="}:
                expect(a is b and a in (bool, int) or {a, b} == {str, type(None)}, _SHAPE)
                return bool
            if op.type in {"&&", "||"}:
                expect(a is b is bool, _SHAPE)
                return bool
            if op.type == "+" and str in (a, b):
                self.concatenations[expr] = left, right
                return str
            expect(a is b is int and op.type in {"+", "-", "*", "<", ">", "<=", ">="}, _SHAPE)
            return int if op.type in {"+", "-", "*"} else bool

        expect(kind in {"identifier", "field_access", "method_invocation"}, _SHAPE)
        obj = expr.child_by_field_name("object")
        if self.declared_members and obj:
            # Qualified super can share the owner token with a class access.
            expect(len(children(expr)) == (3 if kind == "method_invocation" else 2), _SHAPE)
        receiver = stack[-1].instance if stack else self.instance_method
        # Field initializers retain the constant-name restriction.
        via_this = (receiver and obj and obj.type == "this" and
                    (not stack or self.nonvirtual and stack[-1].parameters is not None))
        if kind == "method_invocation":
            name = _name(expr.child_by_field_name("name"))
            args = children(expr.child_by_field_name("arguments"))
            expect(not stack or stack[-1].parameters is not None, "call in constant initializer")
            expect(not expr.child_by_field_name("type_arguments"), _SHAPE)
            owner_call = obj and obj.type == "identifier" and obj.text == self.owner
            if obj and not owner_call and not (self.nonvirtual and via_this):
                expect(not args and check(obj) is str and name in (b"length", b"isEmpty"), _SHAPE)
                return int if name == b"length" else bool
            helper = self._resolve(name)
            expect(helper and helper.parameters is not None and helper not in stack, "unknown or cyclic helper")
            if helper.instance:
                expect(receiver and (not obj or via_this), "invalid Java instance call")
            else:
                expect(not via_this, _SHAPE)
            expect(len(args) == len(helper.parameters), "wrong helper arity")
            for arg, (_, typ) in zip(args, helper.parameters):
                expect(check(arg) is typ, "wrong helper argument type")
            nested = {_name(slot): (slot, typ) for slot, typ in helper.parameters}
            result = self._check(helper.expression, nested, stack + (helper,), depth + 1)
            expect(result is helper.result, "wrong helper result")
            self.calls[expr] = (helper, args)
            return result

        if kind == "field_access":
            expect(via_this or _name(obj) == self.owner, "foreign Java field")
            name = _name(expr.child_by_field_name("field"))
        else:
            name = _name(expr)
            if name in scope:
                self.slots[expr], typ = scope[name]
                return typ
            if not stack and name not in self.names:
                slot = self.ir.bindings.declaration(expr)
                expect(slot and declared(slot, "java") in _LOCAL, "missing local declaration")
                self.slots[expr] = slot
                return _LOCAL[declared(slot, "java")]
        field = self._resolve(name)
        expect(field.parameters is None and field not in stack, "invalid or cyclic Java field")
        # Check each read in its lexical context, even for cached values.
        # An instance initializer may use simple names
        # of earlier constant variables, but this.x is not a constant name.
        if field.instance:
            expect(receiver and (kind == "identifier" or via_this), "invalid Java instance read")
        else:
            expect(not via_this, _SHAPE)
        if stack and stack[-1].parameters is None:
            expect(field.declaration.start_byte < stack[-1].declaration.start_byte, "forward Java field")
        result = self._check(field.expression, {}, stack + (field,), depth + 1)
        expect(result is field.result, "wrong field type")
        if field not in self.constants:
            # Validate all initializers, including unreachable ones. Record
            # proof only when the outer field is actually read. Child values
            # are already folded by the recursive type check above.
            self._fold_reads = {}
            try:
                values = self.evaluate(field.expression, {}, 1)
                self._dependencies[field] = tuple(self._fold_reads)
            finally:
                self._fold_reads = None
            expect(len(values) == 1 and next(iter(values))[0] is result, _SHAPE)
            self.constants[field] = next(iter(values))[1]
        self.reads[expr] = field
        return field.result

    def _read_field(self, member):
        if self._fold_reads is not None:
            self._fold_reads[member] = None
        elif ("constant field", member.declaration) not in self.proof:
            # The dependency graph is acyclic and bounded by the checker.
            for dependency in self._dependencies[member]:
                self._read_field(dependency)
            self.note("constant field", member.declaration)

    def evaluate(self, node, env, active, depth=0):
        if not active:
            return {}
        _bound(depth <= self.max_depth, "member evaluation depth limit")
        atom = _strip(node)
        # Reuse syntax and lexical bindings only. The single-bit path
        # charges each visited node, read and combine in traversal order.
        # Wider masks use the ordinary correlated evaluator.
        if active == 1 and node.child_count <= 16:
            if atom in self.slots:
                self.spend()
                values = env.get(self.slots[atom])
                expect(values, "missing local definition")
                self.spend(len(values))
                selected = {key: 1 for key, rows in values.items() if rows & 1}
                expect(len(selected) == 1, "incomplete local definition")
                return selected
            if atom in self.literals:
                self.spend()
                return _constant(self.literals[atom], 1)
            binary = self.binary.get(atom)
            if binary is not None:
                self.spend()
                left, op, right = binary
                a = self.evaluate(left, env, 1, depth + 1)
                if op in {"&&", "||"}:
                    yes, no = _partition(a, "java")
                    if (no if op == "&&" else yes):
                        return _constant(op == "||", 1)
                    b = self.evaluate(right, env, 1, depth + 1)
                    yes, no = _partition(b, "java")
                    return _merge(_constant(True, yes), _constant(False, no))
                return self.combine(a, op, self.evaluate(right, env, 1, depth + 1))
        if atom in self.concatenations:
            # Use declared operand types to identify string concatenation.
            # A String variable can hold null on a particular input row.
            left, right = self.concatenations[atom]
            a = self.evaluate(left, env, active, depth + 1)
            b = self.evaluate(right, env, active, depth + 1)
            self.spend(1 + len(a) * len(b))
            result = {}
            for (_, x), left_mask in a.items():
                for (_, y), right_mask in b.items():
                    if mask := left_mask & right_mask:
                        text = _text(x) + _text(y)
                        _bound(len(text) <= 1024, "concatenation limit exceeded")
                        _merge(result, _constant(text, mask))
            return result
        if atom in self.branches:
            self.spend()
            test, left, right = self.branches[atom]
            yes, no = _partition(self.evaluate(test, env, active, depth + 1), "java")
            return _merge(self.evaluate(left, env, yes, depth + 1), self.evaluate(right, env, no, depth + 1))
        if atom in self.reads:
            self.spend()
            member = self.reads[atom]
            self._read_field(member)
            return _constant(self.constants[member], active)
        if atom in self.calls:
            self.spend()
            helper, args = self.calls[atom]
            self.note("instance helper" if helper.instance else "static helper", helper.declaration)
            bindings = {}
            for arg, (slot, typ) in zip(args, helper.parameters, strict=True):
                values = self.evaluate(arg, env, active, depth + 1)
                expect(all(k is typ for k, _ in values), "invalid primitive argument")
                bindings[slot] = values
            return self.evaluate(helper.expression, bindings, active, depth + 1)
        return super().evaluate(node, env, active, depth)
