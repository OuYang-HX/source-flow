"""Compute only the observable part of the input transformation.

A predicate on a whole input starts in a known state. Only its truth bit
is needed when that input ends. An observer reading the same input twice
still needs the entire observer transformation on both visits.
"""
from itertools import product
from math import prod

from .word_effects import _CLASSES, _ROWS, _limit


def _partition(model,tests,shared):
    width = model.output
    starts = tuple(start for _,start,_ in tests)
    outcomes = {}
    seeds = [tuple(range(width))] if shared else [(k,) for k in range(width)]
    for seed in seeds:
        origin = seed+starts
        seen,queue = {origin},[origin]
        for state in queue:
            model.spend(len(state)*len(model.generators))
            row = sum(1<<bit for j,(bit,_,yes) in enumerate(tests,len(seed)) if state[j]==yes)
            if shared:
                # One simultaneous image of every observer state.
                transform = state[:width]
                outcomes.setdefault((row,transform),tuple(1<<k for k in transform))
            else:
                # An input used once only needs a relation for each predicate row.
                masks = outcomes.setdefault((row,None),[0]*width)
                masks[seed[0]] |= 1<<state[0]
            for generator in model.generators:
                nxt = tuple(generator[k] for k in state)
                if nxt not in seen:
                    _limit(len(seen)<_CLASSES)
                    seen.add(nxt)
                    queue.append(nxt)
        model.projected += len(seen)
    _limit(len(outcomes)<=_CLASSES)
    if shared:
        model.max_maps = max(model.max_maps,len({key[1] for key in outcomes}))
    return tuple((mask,tuple(effect)) for (mask,_),effect in outcomes.items())


def _multiple(roots,code):
    uses = {}
    def add(k,n):
        uses[k] = min(2,uses.get(k,0)+n)
    for root in roots:
        add(root,1)
    for k in reversed(code):
        if k not in uses:
            continue
        for child in code[k]:
            add(child,uses[k])
    return {k for k in uses if uses[k]>1}


def group_tests(model,code,repeated):
    """Return None for a tested expression whose internal joins need full effects."""
    groups = {k:[] for k in repeated}
    fixed = 0
    for bit,(key,start,yes) in enumerate(model.guards):
        while code[key]:
            model.spend()
            if len(code[key])!=1:
                return None
            key = code[key][0]
        if key in model.fixed:
            if model.fixed[key][start]==1<<yes:
                fixed |= 1<<bit
        elif key in groups:
            groups[key].append((bit,start,yes))
        else:
            if model.nodes[key]["kind"] not in ("text-join","text-compose"):
                return None
            # An empty join leaves each automaton in its initial state.
            if start==yes:
                fixed |= 1<<bit

    return groups,fixed


def plan(model,roots,code,repeated):
    mapped = group_tests(model,code,repeated)
    if mapped is None:
        return None
    groups,fixed = mapped
    shared = _multiple(roots,code)
    # Two observations use precisely the same word for every fixed slot.
    shared.update(model.pinned)
    held = sum(1<<bit for k in model.pinned for bit,_,_ in groups[k])
    columns = []
    for key in repeated:
        spec = tuple(groups[key]),key in shared
        if spec not in model.partitions:
            model.partitions[spec] = _partition(model,*spec)
        columns.append(model.partitions[spec])
    size = prod(map(len,columns))
    _limit(model.count+size<=_ROWS)
    model.spend(size*(len(columns)+1))
    model.count += size

    def allowed():
        for variant in product(*columns):
            row = fixed
            for mask,_ in variant:
                row |= mask
            if model.gate[row]=="1":
                model.spend(len(code))
                yield {key:effect for key,(_,effect) in zip(repeated,variant,strict=True)},row & held
    return allowed()
