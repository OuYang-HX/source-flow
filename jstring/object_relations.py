"""Optional Java reference relations using shared states on an acyclic root CFG.

The ordinary object_paths query, reports and budgets remain untouched. Work
at a root block is shared only for equal stores and compatible input sets.
Nested calls have concrete arguments and use the existing object interpreter.
"""

from __future__ import annotations

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from itertools import combinations

from tree_sitter import Node

from .arguments import _at
from .direct_calls import Unresolved, _require
from .domain import Address
from .object_paths import _Cache, _Frame, _Query, _UNKNOWN, _VOID, _field, _kind, _stored
from .structure import enclosing, position
from .typed_calls import TypedCalls

_MAX_WORK = 16384


def _base(node):
    return dict(
        kind="object-relations",
        point="after-statement",
        complete=False,
        variables=[],
        pairs=[],
        allocations=[],
        inputFlags=[],
        ignoredFlags=[],
        calls=[],
        fields=[],
        groups=[],
        assumptions=[],
        reasons=[],
        fullCombinations=None,
        projectedCombinations=None,
        reachingFull=None,
        reachingProjected=None,
        work=0,
        transfers=0,
        joins=0,
        **(position(node) if isinstance(node, Node) else {}),
    )


@dataclass(frozen=True, slots=True)
class _Initial:
    # Bit i is the value of this initial parameter under projected assignment i.
    # None marks a parameter whose initial value must never be observed.
    ones: int | None


class _Values(dict):
    """Refine the current set to the branch containing its least assignment.

    Deterministic evaluation agrees for all assignments still in this set:
    every initial parameter actually read has the representative's value.
    Direct bindings replace a marker, leaving subsequent reads independent
    of the old parameter. No other Java value is interpreted symbolically.
    """

    assignments: int

    def __getitem__(self, slot):
        value = super().__getitem__(slot)
        if not isinstance(value, _Initial):
            return value
        _require(value.ones is not None, "unproved input projection")
        ones = self.assignments & value.ones
        if ones & (self.assignments & -self.assignments):
            self.assignments = ones
            return True
        self.assignments ^= ones
        return False


@dataclass(slots=True)
class _State:
    values: _Values
    heap: dict
    slots: int = 0
    calls: int = 0

    def size(self):
        return 1 + len(self.values) + len(self.heap) + self.slots

    def fork(self):
        # Declare each copy explicitly. Address values and class metadata are
        # immutable for this operation, but each object's field map is private.
        return _State(
            _Values(self.values.items()),
            {ref: (owner, fields.copy()) for ref, (owner, fields) in self.heap.items()},
            self.slots,
            self.calls,
        )

    def key(self):
        heap = frozenset((ref, owner, tuple(fields.items())) for ref, (owner, fields) in self.heap.items())
        return frozenset(self.values.items()), heap, self.slots, self.calls


def _truth_bits(ordinal, count):
    """Alternating runs of 2**ordinal false and true bits. At most 32 bits."""
    run = 1 << ordinal
    return ((1 << count) - 1) // ((1 << run) + 1) << run


def _witness(bits):
    return (bits & -bits).bit_length() - 1


class _Shared(_Query):
    def _project(self, ir, selected, flags):
        """A forward may-analysis of the initial definitions, before solving.

        Join by union. A read that may observe the initial definition keeps the
        flag active even if the branch is later infeasible. Only an unconditional
        direct local bind kills it, after evaluating all reads of that action.
        """
        self.charge(len(ir.blocks) + len(ir.edges))
        order = TopologicalSorter({b: () for b in range(len(ir.blocks))})
        for source, edges in enumerate(ir.succ):
            for target, _ in edges:
                order.add(target, source)
        self.order = tuple(order.static_order())
        initial = {p: 1 << i for i, p in enumerate(flags)}
        incoming = {0: (1 << len(flags)) - 1}
        active = 0
        self.demand = {}
        for b in self.order:
            if b not in incoming:
                continue
            available = incoming[b]
            reads = set()
            for ins in ir.code[b]:
                self.charge(1 + len(ins.reads))
                for name in ins.reads:
                    slot = ir.bindings.declaration(name)
                    bit = initial.get(slot, 0)
                    if available & bit:
                        reads.add(slot)
                        active |= bit
                if ins.action.kind == "bind" and not ins.conditional and not ins.action.compound:
                    available &= ~initial.get(ins.slot, 0)
            self.demand[b] = tuple(reads)
            if b != selected:
                for dest, _ in ir.succ[b]:
                    incoming[dest] = incoming.get(dest, 0) | available
        keep = [i for i in range(len(flags)) if active & (1 << i)]
        _require(len(keep) <= 5, "active Boolean input limit exceeded")
        return keep

    def _merge(self, items):
        if len(items) <= 1:
            return items
        unique = {}
        for mask, state in items:
            self.charge(state.size())
            key = state.key()
            previous = unique.get(key)
            if previous:
                known, shared = previous
                _require(not known & mask, "overlapping object states")
                unique[key] = (known | mask, shared)
                self.joins += 1
            else:
                unique[key] = (mask, state)
        return unique.values()

    def _step(self, frame, block, state, mask):
        """Root only. Use the original evaluator for all expressions and calls."""
        self.charge()
        self.transfers += 1
        self.heap, self.slots, self.invocations = state.heap, state.slots, state.calls
        env = state.values
        env.assignments = mask
        frame.values = env
        branch = None
        for ins in frame.unit.ir.code[block]:
            action = ins.action
            _require(not ins.conditional and not action.compound, "unsupported compound write")
            if action.kind == "store" or (action.kind == "bind" and ins.slot is None):
                # Like object_paths the root receiver is unproved. Nested this
                # stores are handled by the original call interpreter.
                target = action.target
                _require(target.type == "field_access", "unproved root field receiver")
                base = self.expr(frame, _field(target, "object"))
                fields, key, kind = self.member(frame, base, _field(target, "field"), target, store=True)
                fields[key] = _stored(kind, self.expr(frame, action.value))
                continue
            value = self.expr(frame, action.value) if action.value else _VOID
            if action.kind == "bind":
                if value is _VOID:
                    env.pop(ins.slot, None)
                else:
                    env[ins.slot] = _stored(_kind(ins.slot), value)
            elif action.kind == "test":
                _require(type(value) is bool, "unproved branch input")
                branch = value
            else:
                _require(action.kind in ("return", "expr"), "unsupported object instruction")
        state.slots, state.calls = self.slots, self.invocations
        return env.assignments, branch

    def _solve(self, file, info, unit, selected, initial, full_set, visible):
        ir = unit.ir
        groups = {}
        frame = _Frame(file, info.owner, unit, None, (), initial)
        self.active.add(unit.node)
        self.joins = self.transfers = 0
        pending = {0: [(full_set, _State(initial, {}))]}
        finished = 0
        for b in self.order:
            arrivals = pending.pop(b, [])
            _require(len(arrivals) <= 32, "object state limit exceeded")
            for mask, state in self._merge(arrivals):
                while mask:
                    if b == 1:
                        _require(not finished & mask, "overlapping object exits")
                        finished |= mask
                        break
                    # Save a pristine store iff this block might need more
                    # than one evaluation. An unexpected split invalidates
                    # the whole query instead of retrying from a mutated heap.
                    fork = bool(mask & (mask - 1)) and bool(self.demand[b])
                    if fork:
                        self.charge(state.size())
                    current = state.fork() if fork else state
                    covered, branch = self._step(frame, b, current, mask)
                    _require(
                        covered and not covered & ~mask and (fork or covered == mask),
                        "inconsistent object projection",
                    )
                    mask ^= covered
                    if b == selected:
                        _require(not finished & covered, "overlapping object observations")
                        finished |= covered
                        self.charge(len(visible))
                        ids = tuple(
                            self.allocations[ref][0] if isinstance(ref, Address) else None
                            for ref in (current.values.get(d) for d, _ in visible)
                        )
                        groups[ids] = groups.get(ids, 0) | covered
                        continue
                    choices = [
                        dst
                        for dst, label in ir.succ[b]
                        if (label in ("true", "false") and branch is (label == "true"))
                        or (branch is None and label in ("next", "return"))
                    ]
                    _require(len(choices) == 1, "ambiguous object transition")
                    pending.setdefault(choices[0], []).append((covered, current))
        self.active.remove(unit.node)
        _require(not pending and finished == full_set, "incomplete object census")
        _require(groups, "no reaching Boolean input")
        return groups

    def describe(self, file, node, unit):
        method = unit.node
        _require(method.type == "method_declaration", "expected a Java method")
        info, unit, params = self.method(file, method)
        ir = unit.ir
        blocks = ir.selected(node)
        _require(
            len(blocks) == 1
            and ir.nodes[blocks[0]] == node
            and ir.blocks[blocks[0]]["kind"] in ("statement", "return"),
            "expected one complete executable statement",
        )
        block = blocks[0]
        visible = [
            (d, name)
            for d, name, scope, start in unit.bindings.locals_in_order()
            if _kind(d) == "reference"
            and start <= node.end_byte
            and scope.start_byte <= node.start_byte
            and node.end_byte <= scope.end_byte
        ]
        pairs = len(visible) * (len(visible) - 1) // 2
        _require(pairs <= 256, "object pair limit exceeded")
        flags = [p for p in params if _kind(p) == "boolean_type"]
        keep = self._project(ir, block, flags)
        count = 1 << len(keep)
        initial = _Values((p, _UNKNOWN) for p in params)
        for i, p in enumerate(flags):
            initial[p] = _Initial(_truth_bits(keep.index(i), count) if i in keep else None)
        groups = self._solve(file, info, unit, block, initial, (1 << count) - 1, visible)
        self.charge(len(groups) * (pairs + len(visible) + len(keep)))
        weight = 1 << (len(flags) - len(keep))
        rows = []
        for ids, bits in sorted(groups.items(), key=lambda it: _witness(it[1])):
            witness = _witness(bits)
            full = sum(((witness >> i) & 1) << ordinal for i, ordinal in enumerate(keep))
            rows.append(
                dict(
                    valuationSet=bits,
                    objects=list(ids),
                    projectedWitness=witness,
                    fullWitness=full,
                    projectedCount=bits.bit_count(),
                    fullCount=bits.bit_count() * weight,
                )
            )
        variables = []
        for index, (decl, name) in enumerate(visible):
            ids = {row[index] for row in groups}
            variables.append(
                dict(
                    id=ir.slots[decl],
                    name=name,
                    declaration=position(decl),
                    visible=True,
                    objects=sorted(ids - {None}),
                    unknown=None in ids,
                )
            )
        relations = []
        for i, j in combinations(range(len(visible)), 2):
            left, right = variables[i], variables[j]
            if left["unknown"] or right["unknown"]:
                relation = "unknown"
            else:
                same = {ids[i] == ids[j] for ids in groups}
                relation = "may" if len(same) == 2 else "must" if True in same else "distinct"
            relations.append(dict(left=left["id"], right=right["id"], relation=relation))
        allocations = [
            dict(
                _at(ref.file, ref.site),
                id=idx,
                declaration=_at(owner.file, _field(owner.owner.node, "name")),
                context=[_at(self.sites[s], s) for s in ref.context],
            )
            for ref, (idx, owner) in self.allocations.items()
        ]
        reaching = sum(r["projectedCount"] for r in rows)
        return dict(
            _base(node),
            complete=True,
            selectedBlock=block,
            variables=variables,
            pairs=relations,
            groups=rows,
            allocations=allocations,
            inputFlags=[dict(_at(file, flags[i]), ordinal=i) for i in keep],
            ignoredFlags=[
                dict(_at(file, p), ordinal=i, reason="no initial read before observation or exit")
                for i, p in enumerate(flags)
                if i not in keep
            ],
            fullCombinations=count * weight,
            projectedCombinations=count,
            reachingFull=reaching * weight,
            reachingProjected=reaching,
            transfers=self.transfers,
            joins=self.joins,
            calls=[dict(site=_at(f, n), target=_at(t, d)) for f, n, t, d in self.calls],
            fields=[
                dict(site=_at(f, n), declaration=_at(t, d), kind="write" if w else "read")
                for f, n, t, d, w in self.fields
            ],
            assumptions=[
                "valid Java in the supplied snapshot",
                "ordinary single-threaded evaluation",
                "normal completion through the selected statement",
                "independent boolean inputs in declaration order",
            ],
        )


def describe(flow, file: str, node: Node, unit, *, max_work: int = _MAX_WORK) -> dict:
    """Explicit projected relation. This query cannot alter an object_paths report."""
    query = None
    try:
        _require(type(max_work) is int and 0 < max_work <= _MAX_WORK, "invalid object work limit")
        _require(
            type(file) is str
            and len(file) <= 1024
            and isinstance(node, Node)
            and unit
            and unit.lang == "java"
            and flow.ev.language_of(file) == "java"
            and isinstance(flow.resolver, TypedCalls)
            and flow.resolver.ev is flow.ev
            and flow.ev.exact_node(file, *node.byte_range) == node
            and unit.node == enclosing(node),
            "expected a current Java statement",
        )
        # Keep class information local to this one query. No result is stored in
        # the original path cache and no candidate state escapes the snapshot.
        query = _Shared(flow, _Cache())
        query.remaining = max_work
        report = query.describe(file, node, unit)
    except Unresolved as exc:
        report = dict(_base(node), reasons=[str(exc)])
    except (ValueError, RecursionError, OverflowError, CycleError):
        report = dict(_base(node), reasons=["unsupported or excessive Java object scope"])
    if query is not None:
        report["work"] = max_work - max(0, query.remaining)
    return report
