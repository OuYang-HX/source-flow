"""Additional integer restrictions relative to a Java expression's static type.

Intervals cover normal evaluations. Precision is measured against the
*selected* type, after numeric promotions. A storage conversion alone may
justify a useful bound on a wider expression without closing its inputs.
"""
from __future__ import annotations

from .conversions import _JAVA
from .direct_calls import Unresolved, arguments, parameters
from .domain import MAX_ALTERNATIVES, Limit, Step, alternatives, evidence, interval
from .integer_calls import _argument
from .integer_storage import _Interpreter, _apply, _operation
from .model import children, text
from .partition import PartitionCalls, PartitionFlow
from .predicates import declared
from .symbols import _modifiers
from .type_facts import _Inference, _Type

_SHIFTS = {"<<", ">>", ">>>"}
_EXTRA = _SHIFTS | {"/", "%", "^", "&", "|"}


def _digits(lo, hi, bit, limit):
    first, last = lo >> bit & 1, hi >> bit & 1
    for d in range(first if limit & 1 else 0, 1+(last if limit & 2 else 1)):
        yield d, limit & ((d == first) | ((d == last) << 1))


def _bitwise(op, a, b, c, d, bits, budget):
    # Bias each signed word by half the domain to make the lexicographic
    # order unsigned. Only the first bit then needs to be inverted.
    half = 1 << (bits-1)
    if c == -half and d == half-1:
        a, b, c, d = c, d, a, b
    if a == -half and b == half-1 and c == d:
        if op == "&":
            return (0 if c >= 0 else -half), c & (half-1)
        if op == "|":
            return (c if c < 0 else c-half), (-1 if c < 0 else half-1)
        return -half, half-1
    # The remaining suffix language depends only on which of the four
    # original endpoints the current prefixes still equal. Both extrema
    # suffice for each such state. No enumeration of input words.
    frontier = {(3, 3): (0, 0)}
    for bit in reversed(range(bits)):
        budget.spend(4*len(frontier))
        sign = int(bit == bits-1)
        upcoming = {}
        for (x, y), (lo, hi) in frontier.items():
            for p, i in _digits(a+half, b+half, bit, x):
                for q, j in _digits(c+half, d+half, bit, y):
                    u, v = p ^ sign, q ^ sign
                    z = (u & v if op == "&" else u | v if op == "|" else u ^ v) ^ sign
                    left, right = 2*lo+z, 2*hi+z
                    if (i, j) in upcoming:
                        low, high = upcoming[i, j]
                        left, right = min(low, left), max(high, right)
                    upcoming[i, j] = left, right
        frontier = upcoming
    return min(x for x, _ in frontier.values())-half, max(y for _, y in frontier.values())-half


def _shift(op, a, b, s, bits):
    if s == 0:
        return a, b
    if op == ">>":
        return a >> s, b >> s
    if op == ">>>":
        mask = (1 << bits)-1
        if a < 0 <= b:
            return 0, mask >> s
        return (a & mask) >> s, (b & mask) >> s
    # Left shift discards the top s bits. At a signed wrap boundary
    # both extremes of the narrower signed domain occur.
    mod = 1 << (bits-s)
    half = mod >> 1
    if (a+half)//mod != (b+half)//mod:
        return -half << s, (half-1) << s
    return ((a+half) % mod-half) << s, ((b+half) % mod-half) << s


def _modulo(a, b, m):
    if b < 0:
        lo, hi = _modulo(-b, -a, m)
        return -hi, -lo
    if a < 0:
        return -min(-a, m-1), min(b, m-1)
    if a//m == b//m:
        return a % m, b % m
    return 0, m-1


def _image(op, alo, ahi, blo, bhi, bits, budget):
    """Hull or conservative enclosure over two independent integral intervals."""
    a, b, c, d = alo, ahi, blo, bhi
    if (op not in _EXTRA or bits not in (4, 8, 16, 32, 64)
            or not -(1 << (bits-1)) <= a <= b < 1 << (bits-1) or c > d
            or op not in _SHIFTS and not -(1 << (bits-1)) <= c <= d < 1 << (bits-1)):
        raise Limit("unsupported integer interval")
    budget.spend()
    if op in _SHIFTS:
        n = min(d-c+1, bits)
        budget.spend(n)
        bounds = [_shift(op, a, b, (c+i) & (bits-1), bits) for i in range(n)]
    elif op in {"/", "%"}:
        if c == d == 0:
            raise Limit("integral division or remainder by zero")
        if op == "/":
            # Monotone on each sign quadrant, except MIN / -1. Include
            # both adjacent points of that exceptional corner (JLS 15.17.2).
            x = {a, b}
            if a == -(1 << (bits-1)) and b > a:
                x.add(a+1)
            y = {c, d} | {k for k in (-2, -1, 1) if c <= k <= d}
            budget.spend(len(x)*len(y))
            values = [_operation(op, i, j, bits) for i in x for j in y if j]
            return min(values), max(values)
        if d-c >= 64:
            if min(abs(c), abs(d)) > max(abs(a), abs(b)) and not c <= 0 <= d:
                return a, b
            size = max(abs(c), abs(d))-1
            return max(-size, min(0, a)), min(size, max(0, b))
        budget.spend(d-c+1)
        bounds = [_modulo(a, b, abs(m)) for m in range(c, d+1) if m]
    else:
        return _bitwise(op, a, b, c, d, bits, budget)
    return min(lo for lo, _ in bounds), max(hi for _, hi in bounds)


def _unwrap(node):
    for _ in range(16):
        if node.type != "parenthesized_expression" or node.child_count > 16:
            break
        parts = children(node)
        if len(parts) != 1:
            break
        node = parts[0]
    return node


class DeclaredCalls(PartitionCalls):
    def _signature(self, source, unit):
        if not unit.child_by_field_name("body"):
            # Only resolve the signature. check_direct still refuses
            # entry into any declaration without a body.
            return parameters(unit, self.ev.language_of(source), declaration=True)
        return super()._signature(source, unit)


def _return_type(resolver, file, node):
    # JLS 8.4.5 does not allow changing the primitive return type
    # on an override. We need an exact declaration, not a body.
    index = resolver._index("java")
    owner = index.owner(file, node)
    obj = node.child_by_field_name("object")
    name = node.child_by_field_name("name")
    if (isinstance(owner, str) or not owner._member or not name or
            node.child_by_field_name("type_arguments") or node.end_byte-node.start_byte > 4096
            or obj and obj.type not in {"this", "identifier"}):
        return None
    static = obj and obj.type == "identifier"
    group = index.method_group(owner, text(obj) if static else None, text(name))
    if isinstance(group, str):
        return None
    target, choices = group
    source = resolver._locations[target.node.parent]
    method = resolver._select(file, node, _Inference(resolver.types), source, choices)
    mods = _modifiers(method)
    if (method.child_by_field_name("type_parameters") or
            index._access(owner, target, mods) or
            "static" not in mods and (static or "static" in _modifiers(owner._member)) or
            len(resolver._signature(source, method)) != len(arguments(node, "java"))):
        return None
    token = declared(method, "java", result=True, storage=True)
    if token in _JAVA:
        return _JAVA[token], Step(source, method.child_by_field_name("type"), "return type")
    return None


class _StorageInference(_Inference):
    """Keep overload selection independent of conditional value analysis."""

    def expr(self, file, node, depth=0):
        if node.type == "method_invocation":
            self._step(depth)
            if found := _return_type(self.owner.resolver, file, node):
                return _Type(found[0].name, (found[1],))
        if node.type == "ternary_expression":
            self._step(depth)
            left = node.child_by_field_name("consequence")
            right = node.child_by_field_name("alternative")
            if not left or not right:
                raise Unresolved("incomplete conditional")
            a, b = (_argument(self, file, n, depth+1, updates=True) for n in (left, right))
            if a not in _JAVA or b not in _JAVA:
                raise Unresolved("nonintegral conditional")
            if a == b:
                name = a
            elif "long" in (a, b):
                name = "long"
            elif "int" in (a, b):
                # JLS 15.25: a representable int constant may narrow.
                raise Unresolved("conditional may narrow")
            else:
                name = "short" if {a, b} == {"byte", "short"} else "int"
            return _Type(name, ((file, node, "conditional type"),))
        return super().expr(file, node, depth)


class _Bounds(_Interpreter):
    def _width(self, node, depth=0):
        if node and node.type in {"method_invocation", "ternary_expression"} and depth <= 8:
            self.flow.budget.spend(16)
            try:
                query = _StorageInference(self.flow.owner.resolver.types)
                target = _JAVA.get(_argument(query, self.file, node, depth, updates=True))
                if target:
                    return target.bits
            except Unresolved:
                pass
        return super()._width(node, depth)

    def call(self, node):
        result = super().call(node)
        if (result.kind != "unknown" or node.type != "method_invocation" or
                not any(s.role == "unresolved-call" and s.node == node for s in result.steps)):
            return result
        self.flow.budget.spend(16)
        try:
            if found := _return_type(self.flow.owner.resolver, self.file, node):
                typ, origin = found
                return interval(typ.lower, typ.upper, evidence(result.steps, {origin}))
        except Unresolved:
            pass
        return result

    def _compatible_arm(self, expr, kind):
        if kind == "integer":
            try:
                query = _StorageInference(self.flow.owner.resolver.types)
                if _argument(query, self.file, expr, updates=True) in _JAVA:
                    return True
            except Unresolved:
                pass
        return super()._compatible_arm(expr, kind)

    def _binary_result(self, left, op, right, a, b, width):
        # Two plain reads of the same primitive slot have a diagonal
        # relation. Fields, arrays and calls may change between reads.
        left, right = _unwrap(left), _unwrap(right)
        if (op in {"-", "*", "^", "/", "%", "&", "|"} and width in {32, 64}
                and left.type == right.type == "identifier" and a.kind == b.kind == "integer"):
            names = self.flow.ir.bindings
            decl = names.declaration(left)
            if (decl is not None and decl == names.declaration(right)
                    and self.flow.storage.get(decl) in _JAVA):
                steps = evidence(a.steps, b.steps, {Step(self.file, decl, "same local")})
                if op in {"-", "^"}:
                    return interval(0, 0, steps)
                if op in {"/", "%"}:
                    if a.values == (0,):
                        raise Limit("integral division or remainder by zero")
                    n = int(op == "/")
                    return interval(n, n, steps)
                if op in {"&", "|"}:
                    return a.via(steps)
                if a.values:
                    return alternatives("integer", (_operation(op, n, n, width) for n in a.values), steps)
                lo, hi = a.lower, a.upper
                if lo is not None and hi is not None and max(lo*lo, hi*hi) < 1 << (width-1):
                    return interval(0 if lo <= 0 <= hi else min(lo*lo, hi*hi), max(lo*lo, hi*hi), steps)
        return self.apply(op, a, b, width)

    def apply(self, op, a, b, bits):
        if (op not in _EXTRA or bits not in {32, 64} or a.kind != b.kind or a.kind != "integer"
                or None in (a.lower, a.upper, b.lower, b.upper)):
            return _apply(op, a, b, bits)
        if a.values and b.values and len(a.values)*len(b.values) <= 32:
            if op in {"/", "%"} and 0 in b.values and len(b.values) > 1:
                self.flow.budget.spend(len(a.values)*len(b.values))
                return alternatives("integer", (_operation(op, x, y, bits)
                                                 for x in a.values for y in b.values if y),
                                    evidence(a.steps, b.steps))
            return _apply(op, a, b, bits)
        if op not in _SHIFTS and not -(1 << (bits-1)) <= b.lower <= b.upper < 1 << (bits-1):
            # A narrower compound store can have a wider right operand.
            return _apply(op, a, b, bits)
        lo, hi = _image(op, a.lower, a.upper, b.lower, b.upper, bits, self.flow.budget)
        steps = evidence(a.steps, b.steps)
        if hi-lo < MAX_ALTERNATIVES:
            # Preserve impossible bits in the operand as exclusions when
            # materializing a small MAY set. E.g. x & 6 cannot be odd.
            possible = range(lo, hi+1)
            if op in {"&", "|"}:
                for side in (a, b):
                    if side.lower == side.upper:
                        mask = side.lower
                        possible = [x for x in possible if (x & mask if op == "&" else x | mask) == x]
            return alternatives("integer", possible, steps)
        return interval(lo, hi, steps)


def _type(owner, file, node, unit):
    if node == unit.node:
        return owner.storage_type(node, "java", result=True)
    if node.type == "identifier":
        slot = unit.bindings.declaration(node)
        if slot:
            return owner.storage_type(slot, "java")
    # A conditional may retain a narrower type than usual binary
    # promotion. Do not guess its type from an observed value.
    try:
        query = _StorageInference(owner.resolver.types)
        return _argument(query, file, node, updates=True)
    except Unresolved:
        return None


class InferredFlow(PartitionFlow):
    """Separate per-snapshot worklists. The original range API stays type-inclusive."""

    interpreter = _Bounds

    def _evaluate(self, key, file, node, unit):
        if key != "inferred":
            return super()._evaluate(key, file, node, unit)
        node = _unwrap(node)
        current = dict(self.describe("constraints", file, node, unit))
        token = _type(self, file, node, unit)
        domain = _JAVA.get(token)
        current.update(storageType=token if domain else None, basis="unknown")
        limits = current.pop("interval", None)
        if not current["complete"]:
            return current
        if limits:
            state = self.describe("state", file, node, unit)
            if state["complete"] and state.get("elementKind", state["kind"]) == "integer":
                value = state["value"]
                possible = value if type(value) is list else [value]
                if all(type(n) is int for n in possible):
                    return dict(current, basis="finite", interval=limits, values=possible)
            if domain is not None:
                a, b = limits["lower"], limits["upper"]
                if (a is not None and a > domain.lower) or (b is not None and b < domain.upper):
                    return dict(current, basis="narrower", interval=limits)
                current["basis"] = "type-only"
        return dict(current, complete=False, reasons=["no demonstrated restriction beyond the integer type"])
