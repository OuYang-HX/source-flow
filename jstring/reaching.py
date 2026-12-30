"""May-reaching definitions and both edge directions for lexical slots."""
from __future__ import annotations

from collections import deque

from .ir import contains
from .structure import position


def _indices(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


class Reaching:
    """Solve GEN/KILL over bit sets. Undefined-on-entry is an explicit sentinel."""

    def __init__(self, ir):
        self.ir = ir
        self.exhausted = ir.exhausted
        self.reasons = list(ir.reasons)
        self.defs, self.uses = [], []
        self.def_nodes, self.use_nodes = [], []
        if self.reasons:
            return
        masks = {slot: 0 for slot in ir.slots}
        unassigned = initial = 0

        def define(block, name, slot, kind):
            bit = 1 << len(self.defs)
            masks[slot] |= bit
            self.def_nodes.append(name)
            self.defs.append(dict(id=len(self.defs), block=block, slot=ir.slots[slot],
                                  kind=kind, uses=[], **position(name)))
            return bit

        for decl in ir.params:
            initial |= define(0, decl, decl, "parameter")
        definitions = {}
        for block, code in enumerate(ir.code):
            for index, ins in enumerate(code):
                if ins.slot is None:
                    continue
                a = ins.action
                if a.kind in {"catch", "iterate"}:
                    kind = "iteration" if a.kind == "iterate" else "catch"
                elif a.compound:
                    kind = "update"
                else:
                    kind = "uninitialized" if a.value is None else "assignment"
                bit = definitions[block, index] = define(block, a.target, ins.slot, kind)
                if kind == "uninitialized":
                    unassigned |= bit
        for slot in ir.slots:
            if slot not in ir.params:
                sentinel = 1 << (len(self.defs) + ir.slots[slot])
                masks[slot] |= sentinel
                initial |= sentinel
                unassigned |= sentinel
        real = (1 << len(self.defs)) - 1
        effects = []
        for block, code in enumerate(ir.code):
            kill = gen = maybe = 0
            for i, ins in enumerate(code):
                if ins.slot is not None:
                    if not ins.conditional:
                        kill |= masks[ins.slot]
                        gen &= ~masks[ins.slot]
                    gen |= definitions[block, i]
                    maybe |= definitions[block, i]
            effects.append((~kill, gen, maybe))

        # Block numbers follow construction order, not execution order.
        incoming = [None] * len(ir.code)
        incoming[0] = initial
        queue, pending = deque([0]), {0}
        budget = 32_768
        while queue:
            src = queue.popleft()
            pending.remove(src)
            keep, gen, maybe = effects[src]
            out = (incoming[src] & keep) | gen
            for dst, label in ir.succ[src]:
                budget -= 1
                if budget < 0:
                    self.exhausted = True
                    self.reasons.append("definition propagation limit exceeded")
                    return
                # An initializer may throw before the next one in the same statement.
                edge = incoming[src] | maybe if label == "exception" else out
                joined = (incoming[dst] or 0) | edge
                if joined != incoming[dst]:
                    incoming[dst] = joined
                    if dst not in pending:
                        queue.append(dst)
                        pending.add(dst)
        links = 0
        for block, code in enumerate(ir.code):
            state = incoming[block]
            if state is None:
                continue
            for i, ins in enumerate(code):
                for read in ins.reads:
                    slot = ir.bindings.declaration(read)
                    active = state & masks[slot]
                    ids = list(_indices(active & real))
                    links += len(ids)
                    if links > 4096:
                        self.exhausted = True
                        self.reasons.append("definition link limit exceeded")
                        return
                    index = len(self.uses)
                    self.uses.append(dict(id=index, slot=ir.slots[slot], block=block, definitions=ids,
                                          mayBeUnassigned=bool(active & unassigned), **position(read)))
                    self.use_nodes.append(read)
                    for d in ids:
                        self.defs[d]["uses"].append(index)
                if ins.slot is not None:
                    if not ins.conditional:
                        state &= ~masks[ins.slot]
                    state |= definitions[block, i]
        for d in self.defs:
            d["reachable"] = incoming[d["block"]] is not None

    def describe(self, node):
        result = dict(complete=not self.reasons, reasons=self.reasons, selectedBlocks=self.ir.selected(node))
        if self.reasons:
            return result
        # IDs stay stable for every query in the same unit.
        defs = [i for i, n in enumerate(self.def_nodes) if contains(node, n)]
        uses = [i for i, n in enumerate(self.use_nodes) if contains(node, n)]
        reaching = sorted({d for u in uses for d in self.uses[u]["definitions"]})
        readers = sorted({u for d in defs for u in self.defs[d]["uses"]})
        return dict(result, definitions=self.defs, uses=self.uses, selectedDefinitions=defs,
                    selectedUses=uses, reachingDefinitions=reaching, reachedUses=readers)
