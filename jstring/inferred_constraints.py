"""Additional integer restrictions relative to a Java expression's static type.

Intervals cover normal evaluations. Precision is measured against the
*selected* type, after numeric promotions. A storage conversion alone may
justify a useful bound on a wider expression without closing its inputs.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from .conversions import _JAVA
from .direct_calls import Unresolved, _require, arguments, parameters
from .difference_bounds import GuardFrame, difference, refine
from .domain import MAX_ALTERNATIVES, Datum, Limit, Step, alternatives, evidence, interval
from .integer_calls import IntegerCalls, _PRIMITIVES, _argument, _assigned_read
from .integer_constants import conditional_type, integral
from .integer_storage import _Interpreter, _apply, _operation, _refine, store
from .model import children, text
from .modular_forms import arithmetic, seed
from .partition import PartitionCalls, PartitionFlow
from .predicates import converted, declared, truth
from .symbols import _modifiers
from .type_facts import _Inference, _Type
from .typed_calls import NESTING_LIMIT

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


@dataclass(frozen=True, slots=True)
class _Words(Datum):
    """An intermediate word image. The public alternative limit stays eight."""
    words: tuple = ()


def _word_image(op, a, b, bits, budget, steps):
    if op in _SHIFTS and a.exact:
        # All possible counts repeat once per word. A subsequent mask
        # can collapse a large, sparse set to just a few results.
        left = a.values
        right = b.values or range(b.lower,min(b.lower+bits,b.upper+1))
    elif op in {"&","|","^"} and (isinstance(a,_Words) or isinstance(b,_Words)):
        left, right = getattr(a,"words",a.values), getattr(b,"words",b.values)
        if not left or not right or len(left)*len(right)>64:
            return None
    else:
        return None
    budget.spend(len(left)*len(right))
    values = {_operation(op,x,y,bits) for x in left for y in right}
    if len(values)<=MAX_ALTERNATIVES:
        return alternatives("integer",values,steps)
    return _Words(kind="integer",lower=min(values),upper=max(values),nullness="non-null",
                  steps=steps,words=tuple(sorted(values)))


def _shift_values(op, a, b, bits, budget):
    """Return a small image even when the signed hull crosses zero."""
    if a.lower < -(1 << (bits-1)) or a.upper >= 1 << (bits-1):
        return None
    distances = (b.values or range(b.lower, min(b.upper+1, b.lower+bits)))
    values = set()
    for raw in distances:
        s = raw & (bits-1)
        budget.spend()
        if a.values or op == "<<":
            period = 1 << (bits-s)
            if not a.values and min(period, a.upper-a.lower+1) > MAX_ALTERNATIVES:
                return None
            inputs = a.values or range(a.lower, min(a.upper+1, a.lower+period))
            budget.spend(len(inputs))
            values.update(_operation(op,x,s,bits) for x in inputs)
        else:
            pieces = (((a.lower,-1),(0,a.upper)) if op == ">>>" and a.lower < 0 <= a.upper
                      else ((a.lower,a.upper),))
            for low, high in pieces:
                lo, hi = _shift(op,low,high,s,bits)
                if hi-lo >= MAX_ALTERNATIVES:
                    return None
                budget.spend(hi-lo+1)
                values.update(range(lo,hi+1))
        if len(values) > MAX_ALTERNATIVES:
            return None
    return values


def _masked_values(op, mask, lo, hi, bits):
    # A constant leaves only k bits free. Materialize at most the
    # domain limit, including sparse images with a very large hull.
    word = (1 << bits)-1
    free = (mask if op == "&" else ~mask) & word
    if 1 << free.bit_count() > MAX_ALTERNATIVES:
        return None
    half = 1 << (bits-1)
    values = set()
    sub = free
    while True:
        raw = sub if op == "&" else sub | mask
        result = (raw+half) % (half*2)-half
        if lo <= result <= hi:
            values.add(result)
        if not sub:
            return values
        sub = (sub-1) & free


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
    # Unique name lookup alone cannot prove invocation conversion.
    require_applicability = True
    # JLS 5.1.2/5.3: applicability alone says nothing about exact values.
    declaration_kinds = IntegerCalls.declaration_kinds | {"floating_point_type"}
    conversions = _PRIMITIVES

    def _select(self, file, node, query, source, choices):
        # Overload choice uses the source type of the whole conditional.
        # A reachable constant in either arm is not the argument's type.
        typed = _ActualInference(query.owner)
        typed.work = query.work
        try:
            return super()._select(file,node,typed,source,choices)
        finally:
            query.work = typed.work

    def _signature(self, source, unit):
        if not unit.child_by_field_name("body"):
            # Only resolve the signature. check_direct still refuses
            # entry into any declaration without a body.
            return parameters(unit, self.ev.language_of(source), declaration=True)
        return super()._signature(source, unit)


class _LinearSteps(DeclaredCalls):
    """Private, query-local type proofs for a chain of ordinary invocations."""

    certified = None

    def resolve(self, file, node):
        if self.certified and self.certified[0]==(file,node):
            return self.certified[1]
        return super().resolve(file,node)

    def _select(self, file, node, query, source, choices):
        winner = super()._select(file,node,query,source,choices)
        self.single = len(choices)==1
        return winner


class ApplicationCalls(DeclaredCalls):
    """Handle a straight spine iteratively when recursive type dispatch stops.

    An already checked monomorphic application establishes a new input type.
    Consecutive overloads keep the original dispatch depth. No values, bodies
    or effects are evaluated here. The interpreter still pays for every call.
    """

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self._checked = {}

    def resolve(self, file, node):
        try:
            return super().resolve(file,node)
        except Unresolved as exc:
            if self._levels or str(exc)!=NESTING_LIMIT:
                raise
        return self._linear(file,node)

    def _linear_steps(self):
        return _LinearSteps(self.ev,max_nodes=self._max_nodes,unit_for=self._unit_for)

    def _linear(self, file, node):
        _require(node.descendant_count<=4096 and node.end_byte-node.start_byte<=4096,NESTING_LIMIT)
        if (file,node) in self._checked:
            return self._checked[file,node][0]
        spine = []
        base = None
        depth = 0
        # Match the interpreter's maximum expression depth. Only direct
        # argument edges are eligible. Unknown receivers are never elided.
        while node.type=="method_invocation":
            _require(len(spine)<32 and not node.child_by_field_name("object"), NESTING_LIMIT)
            if (file,node) in self._checked:
                saved,unique,cost = self._checked[file,node]
                if unique:
                    _require(len(spine)+cost<=32,NESTING_LIMIT)
                    base,depth = ((file,node),saved),cost
                    break
            actual = arguments(node,"java")
            _require(len(actual)<=16,NESTING_LIMIT)
            spine.append(node)
            if len(actual)!=1 or actual[0].type!="method_invocation":
                break
            node = actual[0]
        _require(spine and (base or len(spine)>1),NESTING_LIMIT)
        # Keep the snapshot indexes, isolate the results and active heights.
        steps = self._linear_steps()
        steps._groups,steps._locations = self._groups,self._locations
        steps._signatures,steps._type_cache = self._signatures,self._type_cache
        steps.certified = base
        for site in reversed(spine):
            target = steps.resolve(file,site)
            hint = target.unit.child_by_field_name("type")
            _require(hint and hint.type in self.declaration_kinds and
                     not target.unit.child_by_field_name("dimensions"), NESTING_LIMIT)
            steps.certified = ((file,site),target) if steps.single else None
            depth += 1
            if len(self._checked)<512:
                self._checked[file,site] = target,steps.single,depth
        return target


def _return_type(resolver, file, node):
    # JLS 8.4.5 does not allow changing the primitive return type
    # on an override. We need an exact declaration, not a body.
    try:
        # A successfully bound method already passed invocation checks.
        # Asking the resolver again reuses its per-snapshot declaration.
        bound = resolver.resolve(file, node)
    except Unresolved:
        # An abstract signature can still supply a declared return type.
        pass
    else:
        token = declared(bound.unit, "java", result=True, storage=True)
        if token in _JAVA:
            return _JAVA[token], Step(bound.file, bound.unit.child_by_field_name("type"), "return type")
        return None
    obj = node.child_by_field_name("object")
    if obj is not None and (lookup := getattr(resolver, "receiver_type", None)):
        if found := lookup(file, node):
            return found
    index = resolver._index("java")
    owner = index.owner(file, node)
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

    primitive_operands = True

    def expr(self, file, node, depth=0):
        if node.type == "method_invocation":
            self._step(depth)
            if found := _return_type(self.owner.resolver, file, node):
                return _Type(found[0].name, (found[1],))
        if node.type == "ternary_expression":
            self._step(depth)
            condition = node.child_by_field_name("condition")
            left = node.child_by_field_name("consequence")
            right = node.child_by_field_name("alternative")
            if not condition or not left or not right:
                raise Unresolved("incomplete conditional")
            if _argument(self, file, condition, depth+1, updates=True) != "boolean":
                raise Unresolved("expected a boolean condition")
            a, b = (_argument(self, file, n, depth+1, updates=True) for n in (left, right))
            if a == b == "boolean":
                return _Type("boolean", ((file, node, "conditional type"),))
            if a in _PRIMITIVES and b in _PRIMITIVES and "boolean" not in (a,b):
                for token in ("double","float"):
                    if token in (a,b):
                        return _Type(token, ((file, node, "conditional type"),))
            if a not in _JAVA or b not in _JAVA:
                raise Unresolved("nonintegral conditional")
            known = None
            if a!=b and "int" in (a,b) and "long" not in (a,b):
                known = integral(self,left if a=="int" else right,depth+1)
            name = conditional_type(a,b,known)
            return _Type(name, ((file, node, "conditional type"),))
        return super().expr(file, node, depth)


class _ActualInference(_StorageInference):
    """Route nested calls through the dispatch stack and its depth limit."""

    def expr(self, file, node, depth=0):
        if node.type == "method_invocation":
            return _Inference.expr(self,file,node,depth)
        return super().expr(file,node,depth)

    def binding(self, file, node, depth=0):
        from .structure import enclosing
        owner = enclosing(node)
        slot = self.owner._locals(owner,"java").declaration(node)
        if slot and slot.parent.type=="variable_declarator":
            parent = node.parent
            store_only = (parent.type=="assignment_expression" and
                          parent.child_by_field_name("left")==node and
                          (op:=parent.child_by_field_name("operator")) and op.type=="=")
            value = slot.parent.child_by_field_name("value")
            if not store_only and not (value and value.end_byte<=node.start_byte):
                _assigned_read(self,owner,node)
        return super().binding(file,node,depth)


class _NoConditionOutcome(Limit):
    """A proven arithmetic exception on an evaluated part of a test."""


class _Bounds(_Interpreter):
    _blocked = False
    _conditional = 0

    def __init__(self, flow, block, frame):
        if not flow.cycles and not isinstance(frame, GuardFrame):
            frame = GuardFrame.wrap(frame)
        if block == 0 and not flow.cycles:
            seed(flow,frame)
        super().__init__(flow, block, frame)

    def transfer(self, ins):
        if ins.action.kind == "return":
            # The IR normalizes parentheses for evaluation. Retain the
            # written operand's full range in source evidence.
            operand = ins.region
            while (parent := operand.parent) is not None and parent.type == "parenthesized_expression":
                self.flow.budget.spend()
                operand = parent
            if operand is not ins.region:
                ins = replace(ins, region=operand)
        try:
            return super().transfer(ins)
        except _NoConditionOutcome:
            outgoing = self.flow.ir.succ[self.block]
            if (ins.action.kind != "test" or self.flow.cycles or not outgoing
                    or not all(tag in {"true","false"} for _,tag in outgoing)):
                raise
            self._blocked = True

    def choice(self, node):
        # An exception in only one arm cannot rule out the whole test.
        self._conditional += 1
        try:
            return super().choice(node)
        finally:
            self._conditional -= 1

    def logical(self, left, value, op, right):
        optional = truth(value, self.lang) is None
        self._conditional += optional
        try:
            return super().logical(left, value, op, right)
        finally:
            self._conditional -= optional

    def assume(self, node, yes, frame, ir, **options):
        return (not self._blocked and super().assume(node, yes, frame, ir, **options)
                and refine(self.flow, frame, node, yes))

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
        if (op in {"/","%"} and width in {32,64} and b.values == (0,)
                and b.kind == a.kind == "integer" and not self._conditional and self.flow.capture):
            raise _NoConditionOutcome("integral division or remainder by zero")
        if (op in {"/","%"} and width in {32,64} and a.kind == b.kind == "integer"
                and right.type == "identifier" and self.flow.ir.bindings.unchanged_parameter(right)):
            # On the normal successor the divisor cannot be zero.
            slot = self.flow.ir.bindings.declaration(right)
            restricted = _refine(b,"!=",0,"java")
            if (not b.values and b.lower is not None and b.upper is not None
                    and b.lower < 0 < b.upper and b.upper-b.lower <= MAX_ALTERNATIVES):
                restricted = alternatives("integer",(n for n in range(b.lower,b.upper+1) if n),b.steps)
            if restricted is not None and restricted != b:
                self.frame.env[slot] = restricted.via({Step(self.file,right,"normal divisor")})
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
            if op == "-" and (bounds := difference(self.flow, self.frame, left, right)):
                lo, hi = bounds
                if (a.lower is not None and b.upper is not None and a.upper is not None
                        and b.lower is not None and (lo > a.lower-b.upper or hi < a.upper-b.lower)
                        and not (a.values and b.values)):
                    value = interval(lo,hi,evidence(a.steps,b.steps))
                    return store(value, "long" if width==64 else "int", wrap=True)
        return self.apply(op, a, b, width)

    def apply(self, op, a, b, bits):
        if op in {"+","-","*"}:
            return arithmetic(op,a,b,bits,_apply(op,a,b,bits),self.flow.budget)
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
        steps = evidence(a.steps, b.steps)
        if points := _word_image(op,a,b,bits,self.flow.budget,steps):
            return points
        if op in _SHIFTS:
            if points := _shift_values(op,a,b,bits,self.flow.budget):
                return alternatives("integer",points,steps)
        lo, hi = _image(op, a.lower, a.upper, b.lower, b.upper, bits, self.flow.budget)
        if op in {"&","|"} and hi-lo >= MAX_ALTERNATIVES:
            for side in (a,b):
                if side.exact and (points := _masked_values(op,side.lower,lo,hi,bits)):
                    self.flow.budget.spend(len(points))
                    return alternatives("integer",points,steps)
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

    def immediate(self, caller, run, node, target, args):
        """A literal or a formal in a sole return needs no callee graph.

        All argument effects and invocation checks have run. The older
        scalar cache records calls it inspected, including unused inputs.
        It cannot distinguish their sites from actual value dependencies.
        """
        method = target.unit
        if (method.type != "method_declaration" or method.has_error or method.descendant_count > 256
                or method.end_byte - method.start_byte > 16384):
            return None
        body = method.child_by_field_name("body")
        statements = children(body) if body else ()
        if len(statements) != 1 or statements[0].type != "return_statement":
            return None
        operands = children(statements[0])
        if len(operands) != 1:
            return None
        written = operands[0]
        result = _unwrap(written)
        sites = {Step(caller.file, node, "call"), Step(target.file, method, "callee"),
                 Step(target.file, written, "return")}
        if result.type == "identifier":
            matched = [i for i,p in enumerate(target.params) if p.text == result.text]
            if len(matched) != 1:
                return None
            index, = matched
            param = target.params[index]
            token = self.storage_type(param, "java")
            if token not in _JAVA and token != "boolean":
                return None
            value = converted(args[index], token)
            sites.add(Step(target.file, param, "parameter"))
        elif result.type in {"true","false","character_literal"} or result.type.endswith("_integer_literal"):
            value = self.constant(result, "java")
        else:
            return None
        dest = self.storage_type(method, "java", result=True)
        if dest not in _JAVA and dest != "boolean":
            return None
        # Debit entry, return, two edges, operand and written grouping.
        caller.budget.spend(4 + written.descendant_count + 2*(len(args)//8 + len(run.frame.heap)))
        return converted(value, dest).via(sites)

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
