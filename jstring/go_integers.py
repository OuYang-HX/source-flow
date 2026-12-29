"""Bounded Go integer facts for one selected shift in an explicit source snapshot."""
from __future__ import annotations

from dataclasses import dataclass
import operator
from posixpath import dirname, normpath
from types import MappingProxyType

from tree_sitter import Node

from .conversions import _GO, _Input, _Observation, _literal, _points, _require
from .structure import enclosing, position


_NATIVE = {"int", "uint", "uintptr"}
_MAX_INDEXES = 8
_ALIASES = {"byte": "uint8", "rune": "int32"}
_SPECS = {"const_spec", "var_spec", "type_spec", "type_alias"}
_GROUPS = {"type_declaration", "var_declaration", "var_spec_list", "const_declaration",
           "import_declaration", "import_spec_list"}
_OPERATIONS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "&": operator.and_,
               "|": operator.or_, "^": operator.xor, "&^": lambda a, b: a & ~b}
# Never evaluate a host-language shift by a source-supplied count.
_POWERS = tuple(2 ** i for i in range(257))


def _parts(node):
    _require(node and node.child_count <= 128, "Go syntax list limit exceeded")
    return [n for n in node.named_children if not n.is_extra]


def _one(node):
    parts = _parts(node)
    _require(len(parts) == 1, "expected a single Go expression")
    return parts[0]


def _name(node):
    _require(node and node.end_byte - node.start_byte <= 128, "Go identifier limit exceeded")
    return node.text.decode()


def _names(spec):
    # Go's const_spec also assigns the "name" field to separator tokens.
    _require(spec.child_count <= 128, "Go declaration list limit exceeded")
    return [n for n in spec.children_by_field_name("name") if n.is_named and not n.is_extra]


def _qualifier(spec):
    """A spelled alias binds by syntax. Otherwise require the declared package name."""
    alias = spec.child_by_field_name("name")
    if alias:
        _require(alias.type != "dot" and _name(alias) != ".", "uncertain Go import name")
        return _name(alias)
    from .go_packages import standard_name
    path = spec.child_by_field_name("path")
    _require(path and path.type in {"interpreted_string_literal", "raw_string_literal"}
             and path.end_byte - path.start_byte <= 130, "uncertain Go import path")
    raw = path.text
    _require(len(raw) >= 3 and raw[:1] == raw[-1:] and raw[:1] in {b'"', b"`"},
             "unsupported Go import delimiter")
    name = standard_name(raw[1:-1].decode())
    _require(name, "uncertain Go import name")
    return name


def _constant_shift(left, op, right):
    """Compute only small constant subexpressions and check their exact type."""
    _require(left.constant and right.constant, "nonconstant nested Go shift")
    n = right.exact
    _require(0 <= n < len(_POWERS), "Go constant shift count limit exceeded")
    result = left.exact * _POWERS[n] if op == "<<" else left.exact // _POWERS[n]
    return _Value(left.kind, result, True).checked()


@dataclass(frozen=True, slots=True)
class _Binding:
    file: str
    name: Node
    spec: Node
    scope: Node | None


@dataclass(frozen=True, slots=True)
class _Kind:
    # Identity preserves distinct defined types. Only the underlying predeclared
    # spelling may appear in the output, never a source-defined identifier.
    base: str
    identity: str | Node

    def check(self, value):
        if self.base in _GO:
            typ = _GO[self.base]
            _require(typ.lower <= value <= typ.upper, "unrepresentable Go integer")
        else:
            _require(self.base != "uintptr", "platform-dependent Go uintptr")
            bounds = (-2**31, 2**31) if self.base == "int" else (0, 2**32)
            _require(bounds[0] <= value < bounds[1], "platform-dependent Go integer")


@dataclass(frozen=True, slots=True)
class _Value:
    kind: _Kind | None
    exact: int | None = None
    constant: bool = False

    def checked(self):
        if self.exact is not None:
            _require(self.exact.bit_length() <= 256, "Go constant size limit exceeded")
            if self.kind:
                self.kind.check(self.exact)
        return self

    def assigned(self, kind):
        _require(not self.kind or self.kind.identity == kind.identity,
                 "different Go integer types")
        return _Value(kind, self.exact, self.constant).checked()


class _Integers(_Observation):
    def _note(self, file, node, role):
        self.record(dict(file=file, role=role, **position(node)))

    def _step(self, depth):
        self.remaining -= 1
        _require(depth <= 20 and self.remaining >= 0, "Go integer expression limit exceeded")

    def _declare(self, file, spec, scope=None):
        if spec.type == "short_var_declaration":
            names = [_one(spec.child_by_field_name("left"))]
            _require(names[0].type == "identifier", "unsupported Go declaration")
        else:
            names = _names(spec)
        for name in names:
            self.declaration_limit -= 1
            _require(self.declaration_limit >= 0, "Go binding count limit exceeded")
            key = _name(name)
            if key != "_":
                self.declarations.setdefault(key, []).append(_Binding(file, name, spec, scope))

    def _package(self):
        key = self.file, self.unit.node
        indexes = getattr(self.flow, "go_integer_indexes", None)
        if indexes is not None and key in indexes:
            indexes.move_to_end(key)
            self.declarations, self.imports, self.writes, self.may_alias = indexes[key]
            return
        self.declaration_limit = 4096
        self._build()
        # Cache only successful, immutable symbol tables. Proof evidence,
        # arithmetic budgets and contextual conversions are query-local.
        if indexes is not None:
            indexes[key] = (
                MappingProxyType({k: tuple(v) for k, v in self.declarations.items()}),
                MappingProxyType({k: frozenset(v) for k, v in self.imports.items()}),
                frozenset(self.writes), self.may_alias,
            )
            if len(indexes) > _MAX_INDEXES:
                indexes.popitem(last=False)

    def _build(self):
        ev = self.flow.ev
        root = ev.root_of(self.file)
        fn = self.unit.node
        _require(self.lang == "go" and root and fn.parent == root and fn.type == "function_declaration"
                 and not fn.has_error and not fn.child_by_field_name("type_parameters"),
                 "expected a non-generic Go function")
        _require(fn.descendant_count <= 4096, "Go function limit exceeded")
        self.declarations = {}
        self.imports = {}
        folder = dirname(normpath(self.file.replace("\\", "/")))
        budget = 4096
        files = ev.files()
        _require(len(files) <= 256, "Go snapshot file limit exceeded")
        package = None
        for file in files:
            if ev.language_of(file) != "go" or dirname(normpath(file.replace("\\", "/"))) != folder:
                continue
            root = ev.root_of(file)
            _require(root and root.child_count <= budget, "incomplete or oversized Go package")
            budget -= root.child_count
            stack = list(root.named_children)
            names = [_name(_one(n)) for n in stack if n.type == "package_clause"]
            _require(len(names) == 1 and package in (None, names[0]), "inconsistent Go package")
            package = names[0]
            while stack:
                spec = stack.pop()
                if spec.type in _GROUPS:
                    budget -= spec.child_count
                    _require(budget >= 0, "Go package declaration limit exceeded")
                    stack.extend(spec.named_children)
                elif spec.type == "import_spec":
                    qualifier = _qualifier(spec)
                    if qualifier != "_":
                        self.imports.setdefault(file, set()).add(qualifier)
                elif spec.type in _SPECS or spec.type == "function_declaration":
                    self._declare(file, spec)
        self._locals(fn)

    def _locals(self, fn):
        self.writes = set()
        self.may_alias = False
        body = fn.child_by_field_name("body")
        _require(body, "missing Go function body")
        for field in ("parameters", "result"):
            params = fn.child_by_field_name(field)
            if params and params.type == "parameter_list":
                for param in _parts(params):
                    self._declare(self.file, param, body)
        pending = [(body, body)]
        while pending:
            node, scope = pending.pop()
            tag = node.type
            _require(tag not in {"func_literal", "range_clause", "type_switch_statement",
                                 "select_statement", "goto_statement", "receive_statement"},
                     "unsupported Go binding scope")
            if tag in {"block", "if_statement", "for_statement", "expression_switch_statement",
                       "expression_case", "default_case"}:
                scope = node
            if tag in _SPECS or tag == "short_var_declaration":
                self._declare(self.file, node, scope)
            if tag == "assignment_statement":
                for left in _parts(node.child_by_field_name("left")):
                    if left.type == "identifier":
                        self.writes.add(_name(left))
                    else:
                        self.may_alias = True
            elif tag in {"inc_statement", "dec_statement", "selector_expression"}:
                self.may_alias = True
            elif tag == "unary_expression" and node.child_by_field_name("operator").type == "&":
                self.may_alias = True
            pending.extend((child, scope) for child in node.named_children)

    def _lookup(self, file, node):
        key = _name(node)
        _require(key != "_" and key not in self.imports.get(file, ()), "uncertain Go name")
        candidates = []
        for decl in self.declarations.get(key, ()):
            scope = decl.scope
            if scope is not None:
                if (decl.file != file or not scope.start_byte <= node.start_byte < scope.end_byte):
                    continue
                start = (decl.name.start_byte if decl.spec.type in {"type_alias", "type_spec"}
                         else decl.spec.end_byte)
                if start > node.start_byte:
                    continue
            candidates.append(decl)
        if not candidates:
            return None
        def rank(d):
            return d.scope.start_byte if d.scope else -1

        found = max(candidates, key=rank)
        _require(sum(rank(d) == rank(found) for d in candidates) == 1, "ambiguous Go declaration")
        return found

    def _type(self, file, hint, depth):
        self._step(depth)
        _require(hint and hint.type in {"type_identifier", "identifier"},
                 "expected a simple Go integer type")
        name = _name(hint)
        decl = self._lookup(file, hint)
        self._note(file, hint, "declared")
        if name in _GO or name in _NATIVE:
            _require(decl is None, "shadowed predeclared Go type")
            return _Kind(name, _ALIASES.get(name, name))
        _require(decl and decl.spec.type in {"type_spec", "type_alias"}
                 and not decl.spec.child_by_field_name("type_parameters"),
                 "unresolved Go integer type")
        self._note(decl.file, decl.name, "type declaration")
        base = self._type(decl.file, decl.spec.child_by_field_name("type"), depth + 1)
        return base if decl.spec.type == "type_alias" else _Kind(base.base, decl.name)

    def _binding(self, file, node, depth):
        decl = self._lookup(file, node)
        _require(decl and decl.spec.type in {"const_spec", "var_spec", "parameter_declaration",
                                             "short_var_declaration"}, "missing Go integer binding")
        spec = decl.spec
        self._note(decl.file, decl.name, "binding")
        hint = spec.child_by_field_name("type")
        kind = self._type(decl.file, hint, depth + 1) if hint else None
        if spec.type == "parameter_declaration":
            _require(kind, "unsupported Go parameter")
            return _Value(kind)
        constant = spec.type == "const_spec"
        stable = decl.scope is not None and not self.may_alias and _name(node) not in self.writes
        initial = spec.child_by_field_name("right" if spec.type == "short_var_declaration" else "value")
        if not constant and kind and (not stable or initial is None):
            return _Value(kind, 0 if stable and initial is None else None)
        _require(initial, "unsupported Go initializer")
        if spec.type == "short_var_declaration":
            expr = _one(initial)
        else:
            names, values = _names(spec), _parts(initial)
            _require(len(names) == len(values), "unsupported Go initializer arity")
            expr = values[names.index(decl.name)]
        self._note(decl.file, expr, "initializer")
        value = self._read(decl.file, expr, depth + 1)
        if kind:
            value = value.assigned(kind)
        if constant:
            _require(value.constant, "expected a Go constant")
            return value
        return _Value(value.kind or _Kind("int", "int"), value.exact if stable else None).checked()

    def _argument_type(self, args, node, depth):
        call = args.parent
        name = call.child_by_field_name("function")
        _require(name and name.type == "identifier" and not call.child_by_field_name("type_arguments"),
                 "unsupported Go call context")
        decl = self._lookup(self.file, name)
        if not decl or decl.spec.type != "function_declaration":
            _one(args)
            return self._type(self.file, name, depth + 1)
        _require(not decl.spec.child_by_field_name("type_parameters"), "generic Go call context")
        actual, hints = _parts(args), []
        for part in _parts(decl.spec.child_by_field_name("parameters")):
            _require(part.type == "parameter_declaration" and part.child_count <= 128,
                     "unsupported Go formal parameter")
            count = len(_names(part)) or 1
            hints.extend([part.child_by_field_name("type")] * count)
            _require(len(hints) <= 64, "Go call arity limit exceeded")
        _require(len(hints) == len(actual) and node in actual, "unexpected Go argument arity")
        self._note(decl.file, decl.name, "callee")
        return self._type(decl.file, hints[actual.index(node)], depth + 1)

    def _context(self, node, depth):
        """Infer an untyped left operand only for a *nonconstant* shift."""
        owner = node.parent
        while owner and owner.type in {"parenthesized_expression", "expression_list"}:
            self._step(depth)
            _one(owner)
            node, owner = owner, owner.parent
        _require(owner, "missing Go shift context")
        if owner.type == "return_statement":
            hint = self.unit.node.child_by_field_name("result")
            if hint and hint.type == "parameter_list":
                param = _one(hint)
                _require(len(_names(param)) <= 1, "multiple Go results")
                hint = param.child_by_field_name("type")
            return self._type(self.file, hint, depth + 1)
        if owner.type == "var_spec":
            _require(len(_names(owner)) == 1, "multiple Go variables")
            return self._type(self.file, owner.child_by_field_name("type"), depth + 1)
        if owner.type == "assignment_statement":
            op = owner.child_by_field_name("operator")
            target = _one(owner.child_by_field_name("left"))
            _require(op.type not in {"<<=", ">>="} and target.type == "identifier",
                     "unsupported Go assignment context")
            return self._binding(self.file, target, depth + 1).kind
        if owner.type == "argument_list" and owner.parent.type == "call_expression":
            return self._argument_type(owner, node, depth)
        if owner.type == "binary_expression" and owner.child_by_field_name("operator").type in (
                set(_OPERATIONS) | {"%", "/", "==", "!=", "<", "<=", ">", ">="}):
            left, right = (owner.child_by_field_name(k) for k in ("left", "right"))
            peer = right if node == left else left
            return self._read(self.file, peer, depth + 1).kind
        raise ValueError("no fixed Go integer context")

    def _conversion(self, file, node, depth):
        _require(not node.child_by_field_name("type_arguments"), "generic Go call")
        kind = self._type(file, node.child_by_field_name("function"), depth + 1)
        expr = _one(node.child_by_field_name("arguments"))
        source = self._read(file, expr, depth + 1)
        exact = source.exact
        if not source.constant and exact is not None and kind.base in _GO:
            typ = _GO[kind.base]
            exact = (exact - typ.lower) % (2 ** typ.bits) + typ.lower
        return _Value(kind, exact, source.constant).checked()

    def _read(self, file, node, depth):
        self._step(depth)
        _require(node and node.child_count <= 32 and node.end_byte - node.start_byte <= 8192,
                 "Go integer operand limit exceeded")
        if node.type == "int_literal":
            n = _literal("go", node, False).spans[0][0]
            return _Value(None, n, True).checked()
        if node.type == "identifier":
            return self._binding(file, node, depth)
        if node.type == "parenthesized_expression":
            return self._read(file, _one(node), depth + 1)
        if node.type == "call_expression":
            return self._conversion(file, node, depth)
        if node.type == "unary_expression":
            op = node.child_by_field_name("operator").type
            _require(op in {"+", "-", "^"}, "unsupported Go unary operator")
            part = self._read(file, node.child_by_field_name("operand"), depth + 1)
            if part.exact is None or op == "+":
                return part
            n = part.exact
            if op == "-":
                n = -n
            elif part.kind and (part.kind.base == "byte" or part.kind.base.startswith("uint")):
                _require(part.kind.base in _GO, "platform-dependent Go complement")
                n ^= _GO[part.kind.base].upper
            else:
                n = ~n
            return _Value(part.kind, n, part.constant).checked()
        _require(node.type == "binary_expression", "unsupported Go integer expression")
        op = node.child_by_field_name("operator").type
        _require(op in _OPERATIONS or op in {"/", "%", "<<", ">>"}, "unsupported Go integer operator")
        left = self._read(file, node.child_by_field_name("left"), depth + 1)
        right = self._read(file, node.child_by_field_name("right"), depth + 1)
        if op in {"<<", ">>"}:
            return _constant_shift(left, op, right)
        kind = left.kind or right.kind
        if kind:
            left.assigned(kind)
            right.assigned(kind)
        a, b = left.exact, right.exact
        if op in {"/", "%"}:
            _require(b != 0, "zero Go divisor")
        if a is None or b is None:
            return _Value(kind)
        if op in _OPERATIONS:
            exact = _OPERATIONS[op](a, b)
        else:
            q = abs(a) // abs(b)
            if (a < 0) != (b < 0):
                q = -q
            exact = q if op == "/" else a - q * b
        return _Value(kind, exact, left.constant and right.constant).checked()

    def _count(self, value):
        if value.exact is not None:
            n = value.exact
            if value.constant:
                _require(n >= 0 and (value.kind or n < 2**32),
                         "negative or platform-dependent Go shift constant")
            return _points(None, [n], value.constant)
        _require(value.kind and value.kind.base in _GO, "unbounded platform-dependent Go count")
        typ = _GO[value.kind.base]
        return _Input(typ, ((typ.lower, typ.upper),), False)

    def _width(self, node, op, left, right):
        kind = left.kind
        if left.constant and right.constant:
            _require(kind and kind.base in _GO, "untyped Go constant shift has no fixed width")
            _constant_shift(left, op, right)
        if kind is None:
            kind = self._context(node, 0)
            _require(kind, "no fixed Go shift context")
            left.assigned(kind)
            self.note(node, "contextual conversion")
        _require(kind.base in _GO, "platform-dependent Go operand width")
        return _GO[kind.base]

    def describe(self, node):
        from .shifts import _classify

        result = dict(complete=False, reasons=[], negative="unknown", atLeastWidth="unknown",
                      outside="unknown")
        try:
            _require(node and node.type in {"binary_expression", "assignment_statement"}
                     and node.child_count <= 32 and not node.has_error
                     and enclosing(node) == self.unit.node, "expected a Go shift in this function")
            left, op, right = (node.child_by_field_name(k) for k in ("left", "operator", "right"))
            compound = node.type == "assignment_statement"
            _require(op and op.type in ({"<<=", ">>="} if compound else {"<<", ">>"}),
                     "expected a Go shift operator")
            if compound:
                left, right = _one(left), _one(right)
                _require(left.type == "identifier", "unsupported Go compound shift target")
            result["operator"] = op.type
            self.note(left, "operand")
            self.note(op, "operator")
            self.note(right, "count")
            self._package()
            operand = self._read(self.file, left, 0)
            _require(not compound or not operand.constant, "constant Go assignment target")
            distance = self._read(self.file, right, 0)
            count = self._count(distance)
            typ = self._width(node, op.type, operand, distance)
            result.update(complete=True, operand=dict(type=typ.name, bits=typ.bits),
                          **_classify("go", typ.bits, count))
        except ValueError as exc:
            result["reasons"] = [str(exc)]
        result["evidence"] = list(self.steps.values())
        return result


def describe(flow, file: str, node: Node, unit) -> dict:
    """Describe a Go shift or simple compound shift assignment, without updating any fact."""
    return _Integers(flow, file, unit).describe(node)


def refined(flow, file, node, unit):
    """Preserve complete facts without caching an extra unsuccessful lookup."""
    from .shifts import describe as basic
    result = basic(flow, file, node, unit)
    return result if result["complete"] else describe(flow, file, node, unit)
