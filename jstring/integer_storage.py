"""Java integer storage, promotion and cast transfers in an opt-in flow.

Both interpreters use the same basic blocks, binding identities, bounded
fixpoint and direct-call machinery. The extra domain retains signed 64-bit
integers internally. Only the public report applies the JSON number limit.
"""
from __future__ import annotations

from functools import partial
from itertools import product
import operator

from .conversions import _Input, _JAVA, _literal, _points
from .dataflow import DataFlow
from .direct_calls import Unresolved
from .integer_writes import instructions, target
from .domain import (MAX_ALTERNATIVES, Limit, Step, UNKNOWN, alternatives, binary,
                     evidence, interval, literal, narrow)
from .predicates import JAVA_STORAGE, assume, declared, parts
from .state_expressions import Interpreter

_SAFE = (1 << 53)-1
_BITS = {"int": 32, "long": 64, "byte": 8, "short": 16, "char": 16}
_ARITHMETIC = {"+": operator.add, "-": operator.sub, "*": operator.mul}
_BITWISE = {"&": operator.and_, "|": operator.or_, "^": operator.xor}
_SHIFTS = {"<<", ">>", ">>>"}
_EXTRA = set(_ARITHMETIC) | set(_BITWISE) | _SHIFTS | {"/", "%"}


def _constant(node):
    if node.type == "character_literal":
        if node.end_byte - node.start_byte <= 5:
            token = node.text.decode()
            if len(token) == 3 and ord(token[1]) < 65536 and token[1] != "\\":
                return literal(ord(token[1]))
        return UNKNOWN
    try:
        return literal(_literal("java", node, False).spans[0][0])
    except ValueError:
        return UNKNOWN


def _bounds(value, low, high):
    lower = low if value.lower is None else value.lower
    upper = high if value.upper is None else value.upper
    if low <= lower <= upper <= high:
        return interval(lower, upper, value.steps)
    return UNKNOWN.via(value.steps)


def store(value, token, *, wrap=False):
    """Use the complete image, never just two truncated endpoints."""
    target = _JAVA[token]
    if value.kind not in {"integer", "unknown"}:
        return UNKNOWN.via(value.steps)
    lo, hi = target.lower, target.upper
    low, high = value.lower, value.upper
    if low is not None and high is not None and lo <= low <= high <= hi:
        return value
    if not wrap:
        return _bounds(value, lo, hi)
    if low is None or high is None:
        return interval(lo, hi, value.steps)
    source = (_points(None, value.values) if value.values else _Input(None, ((low, high),), False))
    image = source.cast(target)
    if image.finite:
        return alternatives("integer", tuple(x for x, _ in image.spans), value.steps)
    return interval(image.spans[0][0], image.spans[-1][1], value.steps)


def _rank(a, b):
    if a == 64 or b == 64:
        return 64
    return 32 if a and b else None


def _operation(op, a, b, bits):
    if op in _ARITHMETIC:
        result = _ARITHMETIC[op](a, b)
    elif op in _BITWISE:
        result = _BITWISE[op](a, b)
    elif op in _SHIFTS:
        count = b & (bits-1)
        result = (a << count if op == "<<" else a >> count if op == ">>"
                  else (a & ((1 << bits)-1)) >> count)
    else:
        # Java division truncates toward zero, including for large operands.
        quotient = abs(a)//abs(b)
        if (a < 0) != (b < 0):
            quotient = -quotient
        result = quotient if op == "/" else a-quotient*b
    half = 1 << (bits-1)
    return (result+half) % (half*2)-half


def _apply(op, a, b, bits):
    if a.kind != "integer" or b.kind != "integer" or op not in _EXTRA:
        # In particular, do not compare a long as an exact mathematical
        # integer after Java would have rounded it to a floating-point type.
        if {a.kind, b.kind} == {"integer", "float"}:
            return UNKNOWN.via(a.steps, b.steps)
        return binary(op, a, b, "java")
    if op in {"/", "%"} and b.values == (0,):
        # There is no normal successor. Do not manufacture one by first
        # turning this value into a full range, then overwriting it.
        raise Limit("integral division or remainder by zero")
    steps = evidence(a.steps, b.steps)
    if bits is None:
        return binary(op, a, b, "java") if op in _ARITHMETIC else UNKNOWN.via(steps)
    if a.values and b.values and len(a.values)*len(b.values) <= 32:
        if op in {"/", "%"} and 0 in b.values:
            return UNKNOWN.via(steps)
        return alternatives("integer", tuple(_operation(op, x, y, bits)
                                              for x, y in product(a.values, b.values)), steps)
    if op in _ARITHMETIC and None not in (a.lower, a.upper, b.lower, b.upper):
        ends = [_ARITHMETIC[op](x, y) for x in (a.lower, a.upper) for y in (b.lower, b.upper)]
        return store(interval(min(ends), max(ends), steps), "long" if bits == 64 else "int", wrap=True)
    return UNKNOWN.via(steps)


def _refine(value, op, test, lang):
    # Restriction intersects the old range with a mathematical half-space.
    # Its open endpoint can be one beyond Long.MAX_VALUE or Long.MIN_VALUE.
    # Do not wrap before checking emptiness. Enumeration is a MAY set.
    item = narrow(value, op, test, lang, bound=lambda n, _: n)
    if (item is not None and item.kind == "integer" and not item.values and
            item.lower is not None and item.upper is not None and item.upper-item.lower < MAX_ALTERNATIVES):
        return alternatives("integer", range(item.lower, item.upper+1), item.steps)
    return item


class _Interpreter(Interpreter):
    apply = staticmethod(_apply)
    assume = staticmethod(partial(assume, refine=_refine))

    def _storage(self, owner, key):
        shape = self.frame.heap.get(owner.ref)
        if not shape or key is None:
            return None
        if shape.kind == "array":
            return "int" if key == "length" else shape.element
        if shape.kind in {"record", "parameter"}:
            field = self.flow.owner.fields.get(owner.ref, key)
            return field[0] if field else None
        return None

    def location(self, node, access):
        where = super().location(node, access)
        token = self._storage(*where)
        if token in JAVA_STORAGE:
            if not hasattr(self, "_locations"):
                self._locations = {}
            self._locations[node] = token
        return where

    def _width(self, node, depth=0):
        if node is None or depth > 8 or node.end_byte-node.start_byte > 4096 or node.child_count > 32:
            return None
        self.flow.budget.spend()
        kind = node.type
        if kind.endswith("_integer_literal"):
            return 64 if node.text.endswith((b"L", b"l")) else 32
        if kind == "character_literal":
            return 16
        if kind in {"assignment_expression", "update_expression"}:
            return self._width(target(node), depth+1)
        if kind in {"array_access", "field_access"}:
            return _BITS.get(getattr(self, "_locations", {}).get(node))
        if kind == "identifier":
            decl = self.flow.ir.bindings.declaration(node)
            return _BITS.get(self.flow.storage.get(decl))
        if kind == "cast_expression":
            hint = node.child_by_field_name("type")
            if hint and hint.type == "integral_type":
                return _BITS.get(hint.text.decode())
        if kind == "method_invocation":
            try:
                unit = self.flow.owner.resolver.resolve(self.file, node).unit
            except Unresolved:
                return None
            return _BITS.get(declared(unit, "java", result=True, storage=True))
        if kind in {"parenthesized_expression", "unary_expression"} and node.named_child_count == 1:
            size = self._width(node.named_child(0), depth+1)
            return _rank(32, size) if kind == "unary_expression" else size
        if kind == "binary_expression":
            op = node.child_by_field_name("operator")
            if op and op.type in _EXTRA:
                left = self._width(node.child_by_field_name("left"), depth+1)
                right = 32 if op.type in _SHIFTS else self._width(node.child_by_field_name("right"), depth+1)
                return _rank(left, right)
        return None

    def _compound(self, op, current, value, slot, location=None):
        storage = self._storage(*location) if location else self.flow.storage.get(slot)
        if storage not in JAVA_STORAGE:
            if location:
                return UNKNOWN.via(current.steps, value.steps)
            return super()._compound(op, current, value, slot, location)
        if op in {"++", "--"}:
            op, value = op[:1]+"=", literal(1)
        if op[:-1] not in _EXTRA:
            return UNKNOWN.via(current.steps, value.steps)
        # For integral +, -, *, bitwise operators and division the low
        # storage bits are unchanged if the RHS promoted an int to long.
        result = self.apply(op[:-1], current, value, 64 if storage == "long" else 32)
        # The normal heap store performs a plain assignment conversion.
        # A compound write first converts back to the cell's declared width.
        return store(result, storage, wrap=True) if location else result

    def _write(self, node):
        site = target(node)
        slot = self.flow.ir.bindings.declaration(site) if site else None
        token = self.flow.storage.get(slot)
        if token not in JAVA_STORAGE:
            raise Limit("unconfirmed Java integer write")
        # Save the left value before evaluating the RHS, even if the RHS
        # writes to the same slot. Java evaluates operands left to right.
        before = self.frame.env.get(slot, UNKNOWN)
        postfix = False
        if node.type == "update_expression":
            op = next((c.type for c in node.children if c.type in {"++", "--"}), "")
            postfix = next(c for c in node.children if not c.is_extra) == site
            right = UNKNOWN
        else:
            op = node.child_by_field_name("operator").type
            right = self.walk(node.child_by_field_name("right"))
        value = right if op == "=" else self._compound(op, before, right, slot)
        after = store(value, token, wrap=op != "=").via(self.frame.guards, {Step(self.file, node, "definition")})
        self.frame.env[slot] = self.record(site, after)
        return before.via({Step(self.file, node, "postfix")}) if postfix else after

    def _eval(self, node):
        kind = node.type
        if kind in {"assignment_expression", "update_expression"}:
            return self._write(node)
        if kind == "cast_expression":
            hint = node.child_by_field_name("type")
            operand = node.child_by_field_name("value")
            if hint and operand and hint.type == "integral_type" and hint.end_byte-hint.start_byte <= 5:
                token = hint.text.decode()
                if token in _JAVA:
                    return store(self.walk(operand), token, wrap=True)
        if kind == "character_literal" or kind.endswith("_integer_literal"):
            value = self.flow.owner.constant(node, self.lang)
            if value.exact:
                self._immutable(node, value)
            return value
        if kind == "binary_expression" and node.child_count <= 16:
            items = parts(node)
            if len(items) == 3 and items[1].type not in {"&&", "||"}:
                left, op, right = items
                a, b = self.walk(left), self.walk(right)
                width = self._width(node) if op.type in _EXTRA else None
                return self._binary_result(left, op.type, right, a, b, width)
        if kind == "unary_expression" and node.child_count <= 8:
            items = parts(node)
            if len(items) == 2 and items[0].type in {"-", "+", "~"}:
                op, arg = items
                value = self.walk(arg)
                # JLS 3.10.1 permits the positive magnitude of the signed
                # minimum only as the direct operand of unary minus.
                if op.type == "-" and arg.type == "decimal_integer_literal":
                    try:
                        result = literal(_literal("java", arg, True).spans[0][0])
                    except ValueError:
                        return UNKNOWN.via(value.steps)
                    self._immutable(node, result)
                    return result
                if op.type == "+":
                    return value
                return self.apply("^" if op.type == "~" else "*", value, literal(-1), self._width(node))
        return super()._eval(node)

    def _binary_result(self, left, op, right, a, b, width):
        return self.apply(op, a, b, width)

    def _immutable(self, node, value):
        if self.constants is None:
            self.constants = {}
        self.constants[node] = value


def _storage_type(node, lang, *, result=False, c_bool=None):
    kind = declared(node, lang, storage=True, result=result, c_bool=c_bool)
    if (kind != "infer" or lang != "java" or result or not node.parent
            or node.parent.type != "variable_declarator"):
        return kind
    # Only infer directly written integral types. In particular, do not
    # infer a width from the value that happens to be in this slot now.
    value = node.parent.child_by_field_name("value")
    for _ in range(8):
        if not value or value.end_byte-value.start_byte > 4096 or value.child_count > 32:
            return kind
        if value.type != "parenthesized_expression" or value.named_child_count != 1:
            break
        value = value.named_child(0)
    if value and value.type == "cast_expression":
        hint = value.child_by_field_name("type")
        if hint and hint.type == "integral_type" and hint.end_byte-hint.start_byte <= 5:
            token = hint.text.decode()
            return token if token in JAVA_STORAGE else kind
    if value and value.type == "character_literal":
        return "char"
    if value and value.type.endswith("_integer_literal"):
        return "long" if value.text.endswith((b"l", b"L")) else "int"
    return kind


class IntegerFlow(DataFlow):
    """One opt-in Java model. All nested calls use the same storage policy."""

    instructions = staticmethod(instructions)
    interpreter = _Interpreter
    storage_type = staticmethod(_storage_type)
    plain_field_roots = False
    java_elements = DataFlow.java_elements | {t.encode(): t for t in JAVA_STORAGE}

    def constant(self, node, lang, c_bool=None):
        if node not in self.literals and (node.type.endswith("_integer_literal") or node.type == "character_literal"):
            if len(self.literals) >= 4096:
                self.literals.clear()
            self.literals[node] = _constant(node)
        return super().constant(node, lang, c_bool)

    def _evaluate(self, key, file, node, unit):
        return self._transport(key, super()._evaluate(key, file, node, unit))

    @staticmethod
    def _transport(key, report):
        if key == "state" and report.get("elementKind", report.get("kind")) == "integer" and "value" in report:
            values = report["value"]
            if any(abs(n) > _SAFE for n in (values if type(values) is list else (values,))):
                report.pop("value")
                report.pop("elementKind", None)
                report.pop("expressionOnly", None)
                report.update(kind="integer", complete=False, reasons=["integer exceeds exact JSON range"])
        if key == "constraints" and "interval" in report:
            bounds = report["interval"]
            for k, value in bounds.items():
                if value is not None and abs(value) > _SAFE:
                    bounds[k] = None
            if all(n is None for n in bounds.values()):
                report.pop("interval")
        return report
