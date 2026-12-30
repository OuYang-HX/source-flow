"""Small Java difference bounds over stable primitive parameters and optional copies.

Each comparison is valid on the current edge. Store a few conjuncts, take
their intersection at joins, and project signed wrap segments separately.
The conservative interval analysis remains sufficient on its own if any
part of the extra solver is outside its limits.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import product

from .conversions import _JAVA, java_offset
from .domain import MAX_ALTERNATIVES, alternatives, interval
from .predicates import _INVERT, condition_node, parts
from .state_memory import Frame

_SLOTS, _CLAUSES, _BRANCHES = 4, 8, 8


@dataclass(slots=True)
class GuardFrame(Frame):
    guards_int: tuple = ()
    copy_guards: tuple = ()

    @staticmethod
    def wrap(frame, clauses=(), copies=()):
        return GuardFrame(frame.env, frame.heap, frame.guards, frame.result, frame.losses, clauses, copies)

    def copy(self):
        return GuardFrame.wrap(Frame.copy(self), self.guards_int, self.copy_guards)

    def merged(self, other, widen=False):
        base = Frame.merged(self, other, widen)
        if base is self and not widen:
            return self
        other_guards = () if widen or not isinstance(other, GuardFrame) else other.guards_int
        copies = () if widen or not isinstance(other, GuardFrame) else other.copy_guards
        return GuardFrame.wrap(base, tuple(c for c in self.guards_int if c in other_guards),
                               tuple(c for c in self.copy_guards if c in copies))


def _enabled(flow):
    return getattr(flow, "stable_copies", False) is True and not flow.cycles


def _link(flow, frame, node, links):
    """Keep a separate slot for the stored value, including its current bounds."""
    from .stable_copies import ComposedCopy, stable_copy
    proof = stable_copy(flow, node, composed=getattr(flow, "composed_copies", False))
    if proof is None:
        return None
    for slot in (proof.root, *(step.declaration for step in proof.steps)):
        datum = frame.env.get(slot)
        typ = _JAVA[flow.storage[slot]]
        if (not datum or datum.kind != "integer" or None in (datum.lower, datum.upper)
                or not typ.lower <= datum.lower <= datum.upper <= typ.upper):
            return None
    if isinstance(proof, ComposedCopy):
        # The source of each operation is the preceding stored value.
        # Let _models split each wrap and reject the entire oversized product.
        source = proof.root
        for step in proof.steps:
            links.append(((step.declaration, 0, 0), "==", (source, step.delta, step.bits)))
            source = step.declaration
    elif proof.steps:
        target = proof.steps[-1].declaration
        links.append(((target, 0, 0), "==", (proof.root, proof.delta, proof.bits)))
    return proof


def _term(flow, node, frame=None, links=None):
    """A slot plus a constant or just a constant. No fields or movable reads."""
    node = condition_node(node)
    if num := java_offset(node):
        return None, num[0], 0
    delta = bits = 0
    if node.type == "binary_expression" and node.child_count <= 12:
        items = parts(node)
        if len(items) != 3 or items[1].type not in {"+", "-"}:
            return None
        left, right = condition_node(items[0]), condition_node(items[2])
        if items[1].type == "+" and right.type == "identifier":
            left, right = right, left
        if not (item := java_offset(right)):
            return None
        delta, bits = item
        if items[1].type == "-":
            delta = -delta
        node = left
    names = flow.ir.bindings
    if node.type != "identifier":
        return None
    if not names.unchanged_parameter(node):
        if links is None:
            return None
        proof = _link(flow, frame, node, links)
        if proof is None or (bits and not getattr(flow, "composed_copies", False) and proof.bits):
            return None
    slot = names.declaration(node)
    typ = _JAVA.get(flow.storage.get(slot))
    if not typ:
        return None
    return slot, delta, max(bits, typ.bits) if delta else 0


def _collect(flow, node, yes, active, depth=0, frame=None, copies=None):
    flow.budget.spend()
    node = condition_node(node)
    if depth >= 8 or node.child_count > 16 or len(active) >= _CLAUSES:
        return
    if node.type == "unary_expression":
        pair = parts(node)
        if len(pair) == 2 and pair[0].type == "!":
            _collect(flow, pair[1], not yes, active, depth+1, frame, copies)
    if node.type != "binary_expression":
        return
    items = parts(node)
    if len(items) != 3:
        return
    op = items[1].type
    if op in {"&&","||"}:
        if yes == (op == "&&"):
            for child in (items[0],items[2]):
                _collect(flow, child, yes, active, depth+1, frame, copies)
        return
    if op not in {"<","<=",">",">=","==","!="}:
        return
    links = [] if copies is not None else None
    a = _term(flow, items[0], frame, links)
    b = _term(flow, items[2], frame, links)
    if a is None or b is None or a[0] is None and b[0] is None:
        return
    op = op if yes else _INVERT[op]
    if not links and op != "!=" and (a[0] is None or b[0] is None) and not (a[2] or b[2]):
        # Ordinary interval refinement already intersects these edges.
        return
    row = (a, op, b)
    if not links:
        if row not in active:
            active.append(row)
        return
    active = copies
    additions = tuple(dict.fromkeys(c for c in (*links, row) if c not in active))
    if len(active) + len(additions) <= _CLAUSES:
        active.extend(additions)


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


def _solve(flow, frame, links=()):
    # Keep the parameter path available even when extra facts exceed a cap.
    if _enabled(flow) and (frame.copy_guards or links):
        rows = tuple(dict.fromkeys((*frame.guards_int, *frame.copy_guards, *links)))
        if len(rows) <= _CLAUSES:
            solved = _models(GuardFrame.wrap(frame, rows), flow.budget)
            if solved is not None:
                return solved
    return _models(frame, flow.budget) if frame.guards_int else None


def refine(flow, frame, node, yes):
    if flow.cycles or not isinstance(frame, GuardFrame):
        return True
    active = list(frame.guards_int)
    copies = list(frame.copy_guards) if _enabled(flow) else None
    _collect(flow, node, yes, active, frame=frame, copies=copies)
    frame.guards_int = tuple(active)
    if copies is not None and len(active) + len(copies) <= _CLAUSES:
        frame.copy_guards = tuple(copies)
    solved = _solve(flow, frame)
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
        if copies is not None:
            # Keep the modular expression of an unchanged variable while
            # intersecting it with tighter bounds on this particular edge.
            lo, hi = ((min(values), max(values)) if values else
                      (min(lo for lo, _ in spans), max(hi for _, hi in spans)))
            finite = tuple(sorted(values)) if values and len(values) <= MAX_ALTERNATIVES else ()
            frame.env[slot] = replace(datum, lower=lo, upper=hi, values=finite)
        elif values:
            frame.env[slot] = alternatives("integer", values, datum.steps)
        else:
            frame.env[slot] = interval(min(lo for lo,_ in spans), max(hi for _,hi in spans), datum.steps)
    return True


def difference_segments(flow, frame, left, right, witnesses=None):
    if not isinstance(frame,GuardFrame) or (not frame.guards_int and not _enabled(flow)):
        return None
    names = flow.ir.bindings
    x, y = names.declaration(left), names.declaration(right)
    if x is None or y is None:
        return None
    links = []
    if _enabled(flow):
        for node in (left, right):
            if not names.unchanged_parameter(node):
                proof = _link(flow, frame, node, links)
                if not proof:
                    return None
                if witnesses is not None:
                    witnesses.extend(step.initializer for step in proof.steps)
    solved = _solve(flow, frame, links)
    if solved is None:
        return None
    ids, models = solved
    if not models or x not in ids or y not in ids:
        return None
    i, j = ids[x], ids[y]
    return [(-m[j][i], m[i][j]) for m in models]


def difference(flow, frame, left, right):
    parts = difference_segments(flow, frame, left, right)
    if parts:
        return min(lo for lo, _ in parts), max(hi for _, hi in parts)
    return None
