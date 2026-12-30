"""Small Java difference bounds over stable primitive parameters.

Each comparison is valid on the current edge. Store a few conjuncts, take
their intersection at joins, and project signed wrap segments separately.
The conservative interval analysis remains sufficient on its own if any
part of the extra solver is outside its limits.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from .conversions import _JAVA, _literal
from .domain import MAX_ALTERNATIVES, alternatives, interval
from .predicates import _INVERT, condition_node, parts
from .state_memory import Frame

_SLOTS, _CLAUSES, _BRANCHES = 4, 8, 8


@dataclass(slots=True)
class GuardFrame(Frame):
    guards_int: tuple = ()

    @staticmethod
    def wrap(frame, clauses=()):
        return GuardFrame(frame.env, frame.heap, frame.guards, frame.result, frame.losses, clauses)

    def copy(self):
        return GuardFrame.wrap(Frame.copy(self), self.guards_int)

    def merged(self, other, widen=False):
        base = Frame.merged(self, other, widen)
        if base is self and not widen:
            return self
        other_guards = () if widen or not isinstance(other, GuardFrame) else other.guards_int
        return GuardFrame.wrap(base, tuple(c for c in self.guards_int if c in other_guards))


def _token(node):
    negative = False
    if node.type == "unary_expression" and node.child_count <= 6:
        pair = parts(node)
        if len(pair) != 2 or pair[0].type not in {"+", "-"}:
            return None
        negative, node = pair[0].type == "-", pair[1]
    if not node.type.endswith("_integer_literal"):
        return None
    try:
        x = _literal("java", node, negative)
        return x.spans[0][0], x.typ.bits
    except ValueError:
        return None


def _term(flow, node):
    """A slot plus a constant or just a constant. No fields or movable reads."""
    node = condition_node(node)
    if num := _token(node):
        return None, num[0], 0
    delta = bits = 0
    if node.type == "binary_expression" and node.child_count <= 12:
        items = parts(node)
        if len(items) != 3 or items[1].type not in {"+", "-"}:
            return None
        left, right = condition_node(items[0]), condition_node(items[2])
        if items[1].type == "+" and right.type == "identifier":
            left, right = right, left
        if not (item := _token(right)):
            return None
        delta, bits = item
        if items[1].type == "-":
            delta = -delta
        node = left
    names = flow.ir.bindings
    if node.type != "identifier" or not names.unchanged_parameter(node):
        return None
    slot = names.declaration(node)
    typ = _JAVA.get(flow.storage.get(slot))
    if not typ:
        return None
    return slot, delta, max(bits, typ.bits) if delta else 0


def _collect(flow, node, yes, active, depth=0):
    flow.budget.spend()
    node = condition_node(node)
    if depth >= 8 or node.child_count > 16 or len(active) >= _CLAUSES:
        return
    if node.type == "unary_expression":
        pair = parts(node)
        if len(pair) == 2 and pair[0].type == "!":
            _collect(flow, pair[1], not yes, active, depth+1)
    if node.type != "binary_expression":
        return
    items = parts(node)
    if len(items) != 3:
        return
    op = items[1].type
    if op in {"&&","||"}:
        if yes == (op == "&&"):
            for child in (items[0],items[2]):
                _collect(flow, child, yes, active, depth+1)
        return
    if op not in {"<","<=",">",">=","==","!="}:
        return
    a, b = _term(flow,items[0]), _term(flow,items[2])
    if a is None or b is None or a[0] is None and b[0] is None:
        return
    op = op if yes else _INVERT[op]
    if op != "!=" and (a[0] is None or b[0] is None) and not (a[2] or b[2]):
        # Ordinary interval refinement already intersects these edges.
        return
    row = (a, op, b)
    if row not in active:
        active.append(row)


def _segments(term, ids, bounds):
    slot, offset, bits = term
    i = ids[slot]
    lo, hi = bounds[i]
    if not bits:
        return [(i, offset, ())]
    half = 1 << (bits-1)
    mod = 2*half
    segments = []
    # Split before translating. A guard like x+1 > y can hold across
    # overflow, and x+1 must be interpreted in the promoted type.
    for q in range((lo+offset+half)//mod, (hi+offset+half)//mod+1):
        delta = offset-q*mod
        segments.append((i, delta, ((i,0,half-1-delta), (0,i,half+delta))))
    return segments


def _branches(row, ids, bounds):
    a, op, b = row
    for (i,x,left),(j,y,right) in product(_segments(a,ids,bounds),_segments(b,ids,bounds)):
        prefix = left+right
        if op == "==":
            yield prefix+((i,j,y-x),(j,i,x-y))
        if op in {"<","<=","!="}:
            yield prefix+((i,j,y-x-int(op!="<=")),)
        if op in {">",">=","!="}:
            yield prefix+((j,i,x-y-int(op!=">=")),)


def _close(bounds, clauses):
    # Matrix entry [i][j] is an upper bound for variable i minus j.
    # Index zero is a distinguished constant zero.
    m = [[hi-low for low,_ in bounds] for _,hi in bounds]
    for k in range(len(m)):
        m[k][k] = 0
    for edges in clauses:
        for i,j,c in edges:
            if c < m[i][j]:
                m[i][j] = c
    for k, via in enumerate(m):
        for i, row in enumerate(m):
            cost = row[k]
            for j,x in enumerate(via):
                if cost+x < row[j]:
                    row[j] = cost+x
            if row[i] < 0:
                return None
    return m


def _models(frame, budget):
    ids = {None:0}
    bounds = [(0,0)]
    for a,_,b in frame.guards_int:
        for slot,_,width in (a,b):
            if slot in ids:
                continue
            datum = frame.env.get(slot)
            if (len(ids) > _SLOTS or not datum or datum.kind != "integer"
                    or datum.lower is None or datum.upper is None):
                return None
            ids[slot] = len(bounds)
            bounds.append((datum.lower,datum.upper))
    options = []
    count = 1
    for clause in frame.guards_int:
        for slot,_,width in (clause[0],clause[2]):
            if width:
                lo,hi = bounds[ids[slot]]
                if lo < -(1 << (width-1)) or hi >= 1 << (width-1):
                    return None
        choice = tuple(_branches(clause,ids,bounds))
        count *= len(choice)
        if count > _BRANCHES:
            return None
        options.append(choice)
    # Never discard just the expensive branches. Leave interval
    # information alone when the complete product is unaffordable.
    charge = count*(len(bounds)**3+len(options))
    if charge > budget.remaining // 2:
        return None
    budget.spend(charge)
    return ids, [m for x in product(*options) if (m := _close(bounds,x)) is not None]


def refine(flow, frame, node, yes):
    if flow.cycles or not isinstance(frame, GuardFrame):
        return True
    active = list(frame.guards_int)
    _collect(flow, node, yes, active)
    if not active:
        return True
    frame.guards_int = tuple(active)
    solved = _models(frame,flow.budget)
    if solved is None:
        return True
    ids, models = solved
    if not models:
        return False
    for slot,i in ids.items():
        if not i:
            continue
        datum = frame.env[slot]
        spans = [(-m[0][i],m[i][0]) for m in models]
        if datum.values:
            values = {x for x in datum.values if any(lo <= x <= hi for lo,hi in spans)}
            if not values:
                return False
        elif all(hi-lo < MAX_ALTERNATIVES for lo,hi in spans):
            values = {x for lo,hi in spans for x in range(lo,hi+1)}
        else:
            values = None
        if values:
            frame.env[slot] = alternatives("integer", values, datum.steps)
        else:
            frame.env[slot] = interval(min(lo for lo,_ in spans), max(hi for _,hi in spans), datum.steps)
    return True


def difference(flow, frame, left, right):
    if not isinstance(frame,GuardFrame) or not frame.guards_int:
        return None
    names = flow.ir.bindings
    x, y = names.declaration(left), names.declaration(right)
    if x is None or y is None:
        return None
    solved = _models(frame,flow.budget)
    if solved is None:
        return None
    ids, models = solved
    if not models or x not in ids or y not in ids:
        return None
    i, j = ids[x], ids[y]
    return min(-m[j][i] for m in models), max(m[i][j] for m in models)
