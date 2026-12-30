"""Opt-in Java int semantics for the typed finite assertion interpreter.

Validate the full expression tree before walking any input row. Operations
that can complete abruptly (e.g. integer division) run only on visited rows.
"""
from .constant_members import MemberScalars
from .guard_values import expect
from .guards import _constant, _merge, _strip
from .java_int_domain import binary, literal, unary
from .local_assertions import _bound
from .predicates import parts

_INTS = {"decimal_integer_literal", "binary_integer_literal", "octal_integer_literal",
         "hex_integer_literal"}
_BITWISE = {"&", "|", "^"}
_ADDITIONAL = _BITWISE | {"/", "%", "<<", ">>", ">>>"}
_ARITHMETIC = _ADDITIONAL | {"+", "-", "*"}


class IntScalars(MemberScalars):
    java_int = True

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self.unary_nodes = {}

    def _check(self, expr, scope, stack, depth):
        kind = expr.type
        token = expr.child_by_field_name("operator") if kind == "binary_expression" else None
        if kind not in _INTS and kind != "unary_expression" and (
                token is None or token.type not in _ADDITIONAL):
            return super()._check(expr, scope, stack, depth)
        self.spend()
        _bound(depth <= self.max_depth and expr.child_count <= 16, "member expression limit")
        if kind in _INTS:
            _bound(expr.end_byte - expr.start_byte <= 128, "Java integer literal exceeds 128 bytes")
            if expr not in self.literals:
                # JLS 3.10.1 permits 2147483648 only directly under unary minus.
                parent = expr.parent
                prefix = parts(parent) if parent and parent.type == "unary_expression" else ()
                negative = len(prefix) == 2 and prefix[0].type == "-" and prefix[1] == expr
                self.literals[expr] = literal(kind, expr.text, negative_operand=negative)
            return int
        pieces = parts(expr)
        if kind == "unary_expression":
            expect(len(pieces) == 2, "invalid Java unary expression")
            op, term = pieces
            typ = self._check(term, scope, stack, depth + 1)
            expect(op.type == "!" and typ is bool or op.type in {"+", "-", "~"} and typ is int,
                   "wrong Java unary operand")
            self.unary_nodes[expr] = op.type, term
            return typ
        expect(len(pieces) == 3 and pieces[1] == token, "invalid Java binary expression")
        left, op, right = pieces
        a = self._check(left, scope, stack, depth + 1)
        b = self._check(right, scope, stack, depth + 1)
        expect(a is b is int or op.type in _BITWISE and a is b is bool, "wrong Java binary operands")
        self.binary[expr] = left, op.type, right
        return a

    def evaluate(self, node, env, active, depth=0):
        if active and self.unary_nodes:
            op_and_term = self.unary_nodes.get(_strip(node))
            if op_and_term is not None:
                _bound(depth <= self.max_depth, "member evaluation depth limit")
                self.spend()
                op, term = op_and_term
                values = self.evaluate(term, env, active, depth + 1)
                self.spend(len(values))
                result = {}
                for (_, value), mask in values.items():
                    _merge(result, _constant(unary(op, value), mask))
                return result
        return super().evaluate(node, env, active, depth)

    def combine(self, a, op, b):
        # MemberScalars handles String concatenation before reaching this point.
        if op not in _ARITHMETIC:
            return super().combine(a, op, b)
        self.spend(len(a) * len(b))
        result = {}
        for (_, x), xmask in a.items():
            for (_, y), ymask in b.items():
                if mask := xmask & ymask:
                    _merge(result, _constant(binary(op, x, y), mask))
        return result

    def update(self, operation, previous, value):
        self.spend()
        if operation in {"++", "--"}:
            return binary(operation[0], value, 1)
        expect(previous and len(previous) == 1, "missing compound assignment value")
        return binary(operation[:-1], next(iter(previous))[1], value)


class NonvirtualScalars(IntScalars):
    """Allow only statically bound calls on the initialized current receiver."""

    nonvirtual = True
