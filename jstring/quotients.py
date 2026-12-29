"""Bounded integer quotient and remainder sets for one selected expression.

Operate on an overapproximation of the operand pairs. Map dividend intervals
without enumerating their elements. Never feed the results back into state.
"""
from __future__ import annotations

from tree_sitter import Node

from .conversions import _Input, _JAVA, _Observation, _merge, _points, _require
from .domain import MAX_ALTERNATIVES
from .structure import FUNCTIONS
from .type_facts import _parts


def _intervals(spans):
    return _Input(None, _merge(spans), False)


def _membership(value, point):
    if not any(lo <= point <= hi for lo, hi in value.spans):
        return "none"
    return "all" if value.spans == ((point, point),) else "some"


def _overflow(typ, dividend, divisor):
    if not typ or not typ.signed:
        return "none"
    conditions = _membership(dividend, typ.lower), _membership(divisor, -1)
    return "none" if "none" in conditions else "all" if conditions == ("all", "all") else "some"


def _signed(lo, hi, sign):
    return (lo, hi) if sign > 0 else (-hi, -lo)


def _pieces(lo, hi, divisor_sign, floor):
    """Produce intervals for division by |d|, and signs for q and r."""
    if floor:
        # For d < 0 use (-x) // |d| and negate the corresponding residue.
        yield _signed(lo, hi, divisor_sign), 1, divisor_sign
    else:
        # Truncation toward zero on negative inputs is a reflected floor.
        if lo < 0:
            yield (max(-hi, 1), -lo), -divisor_sign, -1
        if hi >= 0:
            yield (max(0, lo), hi), divisor_sign, 1


def _residues(lo, hi, modulus):
    if hi - lo + 1 >= modulus:
        yield 0, modulus - 1
    else:
        first, last = lo % modulus, hi % modulus
        if first <= last:
            yield first, last
        else:
            yield first, modulus - 1
            yield 0, last


def _images(dividend, divisor, floor):
    size = sum(hi - lo + 1 for lo, hi in divisor.spans)
    _require(size <= MAX_ALTERNATIVES and len(dividend.spans) * size <= 32,
             "divisor or interval product limit exceeded")
    quotients, remainders = [], []
    for start, end in divisor.spans:
        for d in range(start, end + 1):
            modulus = abs(d)
            for a, b in dividend.spans:
                for (lo, hi), qsign, rsign in _pieces(a, b, 1 if d > 0 else -1, floor):
                    # Consecutive floor quotients differ by zero or one.
                    quotients.append(_signed(lo // modulus, hi // modulus, qsign))
                    remainders.extend(_signed(x, y, rsign) for x, y in _residues(lo, hi, modulus))
    return _intervals(quotients), _intervals(remainders)


def _common_type(lang, x, y):
    if lang == "python":
        return None, "int"
    if lang == "java":
        typ = _JAVA["long"] if _JAVA["long"] in (x.typ, y.typ) else _JAVA["int"]
        return typ, typ.name
    typ = x.typ or y.typ
    if not typ and lang == "go" and x.constant and y.constant:
        _require(x.fits_i32() and y.fits_i32(), "unproven Go constant precision")
        return None, "untypedInteger"
    _require(typ, "uncertain integer operation type")
    for value in (x, y):
        if value.typ:
            _require((value.typ.bits, value.typ.signed) == (typ.bits, typ.signed),
                     "incompatible integer types")
        else:
            _require((lang == "rust" or value.constant) and value.preservation(typ) == "all",
                     "uncertain inferred operand type")
    return typ, typ.name


def _evaluate(result, lang, left, right):
    typ, name = _common_type(lang, left, right)
    dividend, divisor = _intervals(left.spans), _intervals(right.spans)
    zero = _membership(divisor, 0)
    overflow = _overflow(typ, dividend, divisor)
    if lang == "go":
        _require(not right.constant or zero == "none", "invalid constant Go divisor")
        _require(not (left.constant and right.constant) or overflow == "none", "unrepresentable Go constant")
    floor = lang == "python"
    behavior = dict(zeroDivisor={"java": "ArithmeticException", "python": "ZeroDivisionError"}.get(lang, "panic"),
                    quotientOverflow=("notApplicable" if not typ or not typ.signed else
                                      "panic" if lang == "rust" else "wrap"))
    numbers = dict(dividend=dividend.render(), divisor=divisor.render())
    result.update(type=name, rounding="floor" if floor else "towardZero",
                  remainderSign="divisor" if floor else "dividend", zeroDivisor=zero,
                  quotientOverflow=overflow, behavior=behavior, numbers=numbers)
    _require(zero == "none", "divisor set contains zero")
    _require(lang != "rust" or overflow == "none", "Rust signed division overflow in operand set")
    quotient, remainder = _images(dividend, divisor, floor)
    if overflow != "none":
        # Java and Go define MIN / -1 as MIN and MIN % -1 as zero.
        quotient = quotient.cast(typ)
    fractional = {"all": "none", "some": "some", "none": "all"}[_membership(remainder, 0)]
    numbers.update(quotient=quotient.render(), remainder=remainder.render())
    result.update(complete=True, fractional=fractional)



class _Division(_Observation):
    """Reuse checked primitive types, bindings, interval arithmetic and evidence."""

    def python(self, node, depth=0):
        _require(depth <= 16 and node.child_count <= 32 and node.end_byte - node.start_byte <= 8192,
                 "integer operand limit exceeded")
        if node.type == "identifier":
            bindings = self.unit.bindings
            initial = bindings.initializer(node)
            _require(initial and initial.end_byte <= node.start_byte and self.unit.node.type in FUNCTIONS,
                     "no stable local integer initializer")
            self.note(bindings.declaration(node), "binding")
            self.note(initial, "initializer")
            return self.python(initial, depth + 1)
        if node.type == "parenthesized_expression" and node.named_child_count == 1:
            return self.python(node.named_child(0), depth + 1)
        _require(node.type in {"integer", "unary_operator", "binary_operator"}, "expected integer expression")
        value = self.flow.constant(node, "python")
        _require(value.exact and value.kind == "integer", "unproven built-in integer")
        return _points(None, value.values)

    def local(self, node, depth):
        if self.lang == "rust" and self.unit.bindings.unchanged_parameter(node):
            decl = self.unit.bindings.declaration(node)
            hint, _ = _parts(decl, self.lang)
            if hint and hint.end_byte - hint.start_byte == 3 and hint.text == b"i32":
                self.note(decl, "binding")
                self.note(hint, "declared")
                if value := self.observed(node, self.integer_type(hint)):
                    return value
        return super().local(node, depth)

    def read(self, node, depth):
        if self.lang != "java" or node.type != "ternary_expression":
            return super().read(node, depth)
        # A choice between equally typed integer expressions needs no
        # narrowing conversion, even at the limits of the scalar domain.
        self.remaining -= 1
        _require(depth <= 16 and self.remaining >= 0 and node.child_count <= 32
                 and node.end_byte - node.start_byte <= 8192, "integer choice limit exceeded")
        condition, yes, no = (node.child_by_field_name(k) for k in ("condition", "consequence", "alternative"))
        _require(condition and yes and no, "incomplete integer choice")
        left, right = self.read(yes, depth + 1), self.read(no, depth + 1)
        _require(left.typ and left.typ == right.typ, "uncertain conditional conversion")
        self.note(condition, "guard")
        self.note(yes, "alternative")
        self.note(no, "alternative")
        return _Input(left.typ, _merge((*left.spans, *right.spans)), False)

    def describe(self, node):
        result = dict(complete=False, reasons=[], fractional="unknown",
                      zeroDivisor="unknown", quotientOverflow="unknown")
        try:
            _require(self.lang in {"java", "go", "rust", "python"} and not self.unit.node.has_error
                     and node.type in {"binary_expression", "binary_operator"} and node.child_count <= 32,
                     "expected a supported binary integer expression")
            left, op, right = (node.child_by_field_name(k) for k in ("left", "operator", "right"))
            division = "//" if self.lang == "python" else "/"
            _require(left and op and right and op.type in {division, "%"}, "expected integer division or remainder")
            result["operator"] = op.type
            self.note(left, "dividend")
            self.note(op, "operator")
            self.note(right, "divisor")
            if self.lang == "python":
                x, y = self.python(left), self.python(right)
            else:
                self.context()
                x, y = self.operand(left, 0), self.operand(right, 0)
            _evaluate(result, self.lang, x, y)
        except ValueError as exc:
            result["reasons"] = [str(exc)]
        result["evidence"] = [dict(row, byteOffset=dict(row["byteOffset"])) for row in self.steps.values()]
        return result


def describe(flow, file: str, node: Node, unit) -> dict:
    """Return only position evidence and facts for this selected operation."""
    return _Division(flow, file, unit).describe(node)
