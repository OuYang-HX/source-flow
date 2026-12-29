"""Bounded truth of a reachable TypeScript expression under explicit declarations.

Interpret a small, closed primitive fragment twice. The second run erases
parameter types and can discharge the type assumption. Both runs enumerate
only demanded inputs. Nonzero, nonempty residual classes preserve identity
but do not support arbitrary conversion or equality. No type checker, build
configuration, assertion syntax or ambient library is used as evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from . import declared_scope
from .guard_values import UNDEFINED, expect
from .predicates import parts
from .structure import enclosing, position
from .truth_values import Abrupt, Big, combine, literal, truth, typeof, unary

_STEPS = 4096
_STATES = 128
_BUDGET = "declared expression limit exceeded"
_TYPE = "declared TypeScript types"
_PARAMETERS = {"required_parameter", "optional_parameter"}
_LITERALS = {"null", "undefined", "false", "true", "string", "number"}
_FUNCTIONS = {"function_declaration", "arrow_function"}
_RANGES = ("number", "string", "bigint")
_MISSING = object()


@dataclass(frozen=True, slots=True)
class _Other:
    family: str
    key: bytes


@dataclass(frozen=True, slots=True)
class _Slot:
    key: bytes
    domain: tuple
    hint: object


class _Split(Exception):
    pass


class _Stop(Exception):
    pass


class _Found(Exception):
    pass


def _children(node):
    return [c for c in node.named_children if not c.is_extra]


def _one(node):
    items = _children(node)
    expect(len(items) == 1, "expected a single expression")
    return items[0]


def _key(node):
    expect(node and node.type == "identifier" and node.end_byte - node.start_byte <= 128
           and node.text != b"undefined" and b"\\" not in node.text, "unsupported local name")
    return node.text


def _family(x):
    return x.family if isinstance(x, _Other) else typeof(x)


def _positive(x):
    if isinstance(x, _Other):
        return x.family != "exotic"
    return truth(x, "typescript")


def _nullish(x):
    return x is None or x is UNDEFINED


def _unique(values):
    # In particular False, 0 and 0n are distinct JavaScript values.
    result = {}
    for x in values:
        sign = math.copysign(1, x) if type(x) is float and x == 0 else None
        result[_family(x), x, sign] = x
        expect(len(result) <= 32, _BUDGET)
    return tuple(result.values())


class _Analysis:
    def __init__(self, file, unit, point):
        self.file, self.lang, self.point = file, unit.lang, point
        self.owner = unit.node
        self.remaining = _STEPS
        self.proof = {}
        self.states = 0
        self.inputs = {}
        self.aliases = None
        self.resolving = set()
        self.expanded = {}
        self.literals = {}
        self.fixed = set()
        self.mark(point, "expression")

    def mark(self, node, role):
        if (node, role) not in self.proof:
            expect(len(self.proof) < 64, _BUDGET)
            self.proof[node, role] = dict(file=self.file, role=role, **position(node))

    def charge(self, depth):
        self.remaining -= 1
        expect(self.remaining >= 0 and depth <= 28, _BUDGET)

    def token(self, node):
        if node not in self.literals:
            expect(node.type in _LITERALS, "unsupported primitive")
            self.literals[node] = UNDEFINED if node.type == "undefined" else literal(node, self.lang)
        return self.literals[node]

    def group(self, name, key):
        if name == "boolean":
            return False, True
        if name == "number":
            return 0.0, -0.0, math.nan, _Other(name, key)
        if name == "string":
            return "", _Other(name, key)
        if name == "bigint":
            return Big(0), _Other(name, key)
        expect(name == "symbol", "unsupported declaration type")
        return (_Other(name, key),)

    def named(self, name, key, depth):
        """Expand non-generic local aliases in a closed, unmerged type namespace."""
        if self.aliases is None:
            self.aliases = declared_scope.aliases(self.frames)
        level, alias = self.aliases.get(name, (None, None))
        expect(alias and level <= self.level and not alias.child_by_field_name("type_parameters"), "unresolved or generic type")
        expect(alias not in self.resolving and len(self.resolving) < 16, "cyclic or deep alias chain")
        # Include depth in memo keys so a short path cannot hide an overlong
        # expansion of the same declaration through a second route.
        token = alias, key, depth, len(self.resolving)
        if token not in self.expanded:
            self.mark(alias, "type alias")
            self.resolving.add(alias)
            previous, self.level = self.level, level
            try:
                self.expanded[token] = self.domain(alias.child_by_field_name("value"), key, depth + 1)
            finally:
                self.level = previous
                self.resolving.remove(alias)
        return self.expanded[token]

    def domain(self, node, key, depth=0):
        self.charge(depth)
        expect(node, "missing primitive declaration")
        kind = node.type
        if kind in {"type_annotation", "parenthesized_type"}:
            return self.domain(_one(node), key, depth + 1)
        if kind == "union_type":
            arms = _children(node)
            expect(len(arms) == 2, "incomplete union")
            return _unique(x for arm in arms for x in self.domain(arm, key, depth + 1))
        if kind == "literal_type":
            item = _one(node)
            if item.type == "unary_expression":
                symbols = parts(item)
                expect(len(symbols) == 2 and symbols[0].type == "-" and symbols[1].type == "number",
                       "unsupported negative type")
                value = unary("-", self.token(symbols[1]), self.lang)
            else:
                value = self.token(item)
            if type(value) is float:
                expect(math.isfinite(value), "nonfinite numeric type")
                if value == 0:
                    # Number literal types identify both signs of zero.
                    # Source initializers, by contrast, retain their actual sign.
                    return 0.0, -0.0
            return (value,)
        if kind == "type_identifier" and node.text != b"bigint":
            expect(node.end_byte - node.start_byte <= 128, _BUDGET)
            return self.named(node.text, key, depth)
        expect(kind in {"predefined_type", "type_identifier"}, "unsupported named type")
        return self.group(node.text.decode(), key)

    def input(self, param, optional=False):
        name = param.child_by_field_name("pattern") or param.child_by_field_name("name")
        key = _key(name)
        expect(key not in self.inputs and len(self.inputs) < 16
               and not param.child_by_field_name("value"), "ambiguous or initialized input")
        hint = param.child_by_field_name("type")
        expect(hint and _children(param) == [name, hint], "unsupported parameter")
        options = self.domain(hint, key)
        if optional:
            options = _unique((*options, UNDEFINED))
        self.inputs[key] = _Slot(key, options, hint)

    def prepare(self, root):
        owner = self.owner
        expect(self.lang in {"typescript", "tsx"} and root and not root.has_error
               and enclosing(self.point) == owner, "requires a TypeScript snapshot")
        expect(owner.descendant_count <= 2048 and owner.end_byte - owner.start_byte <= 32768
               and root.child_count <= 256, _BUDGET)
        expect(owner.type in _FUNCTIONS or owner == root, "unsupported expression owner")
        self.root = root
        self.body = owner if owner == root else owner.child_by_field_name("body")
        expect(self.body, "missing source body")
        self.frames = declared_scope.frames(root, owner)
        self.level = len(self.frames) - 1
        self.undefined_ok = None
        if owner != root:
            params = owner.child_by_field_name("parameters")
            expect(params, "expected typed parameters")
            for param in _children(params):
                expect(param.type in _PARAMETERS, "unsupported parameter")
                self.input(param, param.type == "optional_parameter")
        # No declaration may shadow a local in a different block. Check the
        # whole frame even when a var or hoisted declaration follows the point.
        names = set(self.inputs)
        local_types = set()
        work = [self.body]
        while work:
            child = work.pop()
            kind = child.type
            if kind == "type_alias_declaration":
                if owner != root:
                    name = child.child_by_field_name("name")
                    expect(child.parent == self.body and name and len(local_types) < 64
                           and name.text not in local_types and name.text not in (self.aliases or {}),
                           "ambiguous local type declaration")
                    local_types.add(name.text)
                continue
            if kind == "variable_declarator":
                binding = _key(child.child_by_field_name("name"))
                expect(child.parent.type == "lexical_declaration" and binding not in names,
                       "ambiguous or hoisted local")
                names.add(binding)
                expect(len(names) <= 64, _BUDGET)
            elif kind in {"function_declaration", "class_declaration", "function_expression",
                          "arrow_function", "generator_function_declaration", "with_statement",
                          "catch_clause", "import_statement", "enum_declaration", "internal_module"}:
                raise ValueError("unsupported lexical frame")
            work.extend(_children(child))

    def read(self, node):
        key = _key(node)
        value = self.env.get(key, _MISSING)
        expect(value is not _MISSING, "unbound or uninitialized read")
        if not isinstance(value, _Slot):
            return value
        self.mark(value.hint, "input declaration")
        self.consulted = True
        if key not in self.path:
            options = value.domain
            if self.erased:
                # Includes both nullish values, NaN, BigInt, objects and the
                # exceptional falsy object. No disjointness of object identities.
                options = (UNDEFINED, None, False, True,
                           *(x for name in _RANGES for x in self.group(name, key)),
                           *(_Other(t, key) for t in ("symbol", "function", "object", "exotic")))
            raise _Split(key, options)
        return self.path[key]

    def binary(self, op, a, b):
        if op in {"==", "!="}:
            expect(_nullish(a) or _nullish(b), "unsupported loose comparison")
            # Annex B.3.6 extends loose nullish equality to HTMLDDA.
            # It does not extend the ?? operator.
            left = _nullish(a) or _family(a) == "exotic"
            right = _nullish(b) or _family(b) == "exotic"
            return (left and right) == (op == "==")
        if op in {"===", "!=="}:
            if _family(a) != _family(b):
                return op == "!=="
            if isinstance(a, _Other) or isinstance(b, _Other):
                # True for two reads of one primitive atom, disjoint from
                # the exact falsy members of the same primitive family.
                expect(a == b or not isinstance(a, _Other) and not _positive(a)
                       or not isinstance(b, _Other) and not _positive(b), "unproven residual equality")
                return (a == b) == (op == "===")
        expect(not isinstance(a, _Other) and not isinstance(b, _Other), "open primitive operation")
        expect(op in {"===", "!==", "<", ">", "<=", ">=", "+", "-", "*", "/", "%"},
               "unsupported primitive operator")
        return combine(op, a, b, self.lang)

    def expr(self, node, depth=0):
        self.charge(depth)
        expect(node and node.child_count <= 48, _BUDGET)
        kind = node.type
        if kind == "undefined":
            # 'undefined' is a value binding, not a keyword in an expression.
            # Restrict the enclosing file when it might be shadowed.
            if self.owner != self.root:
                if self.undefined_ok is None:
                    self.undefined_ok = declared_scope.ordinary_undefined(self.frames)
                expect(self.undefined_ok, "unproven global undefined")
            value = UNDEFINED
        elif kind in _LITERALS:
            value = self.token(node)
        elif kind == "identifier":
            value = self.read(node)
        elif kind == "parenthesized_expression":
            value = self.expr(_one(node), depth + 1)
        elif kind == "unary_expression":
            tokens = parts(node)
            expect(len(tokens) == 2, "unsupported unary syntax")
            op = tokens[0].type
            arg = self.expr(tokens[1], depth + 1)
            if op == "!":
                value = not _positive(arg)
            elif op == "typeof":
                value = _family(arg)
                if value == "exotic":
                    value = "undefined"
            elif op == "void":
                value = UNDEFINED
            else:
                expect(not isinstance(arg, _Other), "unsupported residual arithmetic")
                value = unary(op, arg, self.lang)
        elif kind == "binary_expression":
            tokens = parts(node)
            expect(len(tokens) == 3, "unsupported binary syntax")
            op = tokens[1].type
            left = self.expr(tokens[0], depth + 1)
            if op in {"||", "&&", "??"}:
                take = _nullish(left) if op == "??" else _positive(left) == (op == "&&")
                value = self.expr(tokens[2], depth + 1) if take else left
            else:
                value = self.binary(op, left, self.expr(tokens[2], depth + 1))
        elif kind == "ternary_expression":
            condition = self.expr(node.child_by_field_name("condition"), depth + 1)
            branch = "consequence" if _positive(condition) else "alternative"
            value = self.expr(node.child_by_field_name(branch), depth + 1)
        else:
            raise ValueError("unsupported expression or effect")
        if node == self.point:
            raise _Found(_positive(value))
        return value

    def statement(self, node, depth=0):
        self.charge(depth)
        kind = node.type
        if kind in {"statement_block", "program"}:
            before = set(self.env)
            for stmt in _children(node):
                self.statement(stmt, depth + 1)
            for name in self.env.keys() - before:
                del self.env[name]
        elif kind == "if_statement":
            condition = node.child_by_field_name("condition")
            self.mark(condition, "branch")
            if _positive(self.expr(condition)):
                self.statement(node.child_by_field_name("consequence"), depth + 1)
            elif alt := node.child_by_field_name("alternative"):
                self.statement(_one(alt), depth + 1)
        elif kind == "return_statement":
            if _children(node):
                self.expr(_one(node))
            raise _Stop
        elif kind == "type_alias_declaration":
            return
        elif kind == "ambient_declaration":
            declaration = _one(node)
            expect(self.owner == self.root and declaration.type == "lexical_declaration"
                   and parts(declaration)[0].type == "const", "unsupported ambient declaration")
            for binding in _children(declaration):
                name = _key(binding.child_by_field_name("name"))
                if name not in self.inputs:
                    self.input(binding)
                self.env[name] = self.inputs[name]
                self.fixed.add(name)
        elif kind == "lexical_declaration":
            mutable = parts(node)[0].type == "let"
            for item in _children(node):
                self.mark(item, "definition")
                name = _key(item.child_by_field_name("name"))
                init = item.child_by_field_name("value")
                expect(init or mutable, "missing initializer")
                if init:
                    self.env[name] = self.expr(init)
                elif any(t.type == "!" for t in item.children):
                    # A definite assignment assertion is erased. It never
                    # manufactures an instance of the annotated type at runtime.
                    self.env[name] = UNDEFINED
                else:
                    # Do not accept a read before definite assignment under
                    # strict checking. A later store may establish the value.
                    self.env[name] = _MISSING
                if not mutable:
                    self.fixed.add(name)
        elif kind == "expression_statement":
            item = _one(node)
            if item.type == "assignment_expression":
                name = _key(item.child_by_field_name("left"))
                expect(name in self.env and name not in self.fixed, "assignment to unknown or fixed name")
                self.mark(item, "assignment")
                self.env[name] = self.expr(item.child_by_field_name("right"))
            else:
                self.expr(item)
        elif kind != "empty_statement":
            raise ValueError("unsupported preceding control or effect")

    def evaluate(self, erased=False):
        self.erased = erased
        self.consulted = False
        pending = [{}]
        directions = set()
        while pending:
            self.states += 1
            expect(self.states <= _STATES, _BUDGET)
            self.path = pending.pop()
            self.env = self.inputs.copy() if self.owner != self.root else {}
            self.fixed.clear()
            try:
                if self.body.type in {"statement_block", "program"}:
                    self.statement(self.body)
                else:
                    self.expr(self.body)
            except _Split as split:
                name, choices = split.args
                expect(len(choices) + len(pending) + self.states <= _STATES, _BUDGET)
                pending.extend({**self.path, name: x} for x in choices)
            except _Found as answer:
                directions.add(answer.args[0])
                expect(len(directions) == 1, "more than one possible direction")
            except _Stop:
                pass
        expect(directions, "no supported path reaches the expression")
        return "always-true" if True in directions else "always-false"


def describe(flow, file, node, unit):
    result = dict(kind="declared-expression-truth", domain="primitive-inputs", **position(node),
                  assumptions=[], verdict="unknown", complete=False)
    run = _Analysis(file, unit, node)
    try:
        run.prepare(flow.ev.root_of(file))
        direction = run.evaluate()
        if run.consulted:
            result["assumptions"] = [_TYPE]
            try:
                unrestricted = run.evaluate(erased=True)
            except (ValueError, ArithmeticError, Abrupt):
                pass
            else:
                if unrestricted == direction:
                    result["assumptions"] = []
        result.update(complete=True, verdict=direction, reasons=[])
    except ValueError as exc:
        result["reasons"] = [str(exc)]
    except (ArithmeticError, Abrupt):
        result["reasons"] = ["unproven normal primitive evaluation"]
    return dict(result, steps=min(_STEPS, _STEPS - run.remaining), states=run.states,
                evidence=list(run.proof.values()))
