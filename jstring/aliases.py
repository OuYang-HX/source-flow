"""Bounded object identity and parameter effects for explicitly selected units."""
from __future__ import annotations

from collections import OrderedDict, deque
from itertools import combinations

from tree_sitter import Node

from .alias_effects import Summary
from .alias_state import Limit, OTHER, UNKNOWN, OBJECTS, State, definite, ids, overlaps
from .alias_transfer import Transfer
from .direct_calls import Unresolved
from .structure import enclosing, position


def _cyclic(edges, successors):
    """Find exactly the blocks in cycles, only paying for SCCs if there is a loop."""
    if not any(e["kind"] in {"back", "continue"} for e in edges):
        return set()
    stack, active, cyclic = [], set(), set()
    numbers, low = {}, {}

    def visit(v):
        numbers[v] = low[v] = len(numbers)
        stack.append(v)
        active.add(v)
        for w in successors[v]:
            if w not in numbers:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in active:
                low[v] = min(low[v], numbers[w])
        if low[v] == numbers[v]:
            group = []
            while True:
                w = stack.pop()
                active.remove(w)
                group.append(w)
                if w == v:
                    break
            if len(group) > 1 or v in successors[v]:
                cyclic.update(group)

    visit(0)
    return cyclic


class _Budget:
    """Replay the same expansion limits on summary hits as on first evaluation."""

    def __init__(self, index):
        self.limit = index.max_steps, index.max_calls, index.max_steps * 8
        self.steps = self.calls = self.nodes = 0

    def usage(self):
        return self.steps, self.calls, self.nodes

    def charge(self, steps=0, calls=0, nodes=0):
        self.steps += steps
        self.calls += calls
        self.nodes += nodes
        if self.steps > self.limit[0] or self.calls > self.limit[1] or self.nodes > self.limit[2]:
            raise Limit("alias analysis budget exceeded")


class _Analysis:
    def __init__(self, index, file, unit, budget, stack, context=()):
        start = budget.usage()
        graph = unit.cfg.describe(unit.node, handles_choices=True)
        if not graph["complete"]:
            raise Unresolved(graph["reasons"][0])
        self.unit = unit
        successors = [[] for _ in graph["blocks"]]
        self.transfer = transfer = Transfer(index, file, unit, budget, stack, context)
        nodes = unit.cfg.block_nodes()
        self.ends = [n.end_byte for n in nodes]
        inputs = {0: transfer.initial()}
        conditions = {}
        for edge in graph["edges"]:
            source = edge["from"]
            if edge["kind"] in {"true", "false"}:
                if source not in conditions:
                    conditions[source] = transfer.boolean(nodes[source])
                flag = conditions[source]
                if flag is not None and flag != (edge["kind"] == "true"):
                    continue
            successors[source].append(edge["to"])
        cyclic = _cyclic(graph["edges"], successors)
        self.after = {}
        queue = deque([0])
        queued = {0}
        while queue:
            budget.charge(steps=1)
            block = queue.popleft()
            queued.remove(block)
            state = inputs[block].copy()
            if block > 1:
                transfer.step(nodes[block], graph["blocks"][block]["kind"], state,
                              block in cyclic)
            self.after[block] = state
            for target in successors[block]:
                if target not in inputs:
                    inputs[target] = state.copy()
                elif not inputs[target].merge(state):
                    continue
                if target not in queued:
                    queued.add(target)
                    queue.append(target)
        self.cost = tuple(n - prev for n, prev in zip(budget.usage(), start, strict=True))
        # Drop worklist scratch space and references back to the snapshot index.
        transfer.finish()

    def summary(self) -> Summary:
        t = self.transfer
        if t.reasons:
            raise Unresolved(sorted(t.reasons)[0])
        if 1 not in self.after:
            raise Unresolved("no reachable function exit")
        s = self.after[1]
        if s.obscured or s.returned & UNKNOWN:
            raise Unresolved("unresolved object effects")
        # Effects of private scratch objects are not mutations of caller state.
        visible = t.objects.parameters
        return Summary(t.objects.paths, s.fields, s.read & visible, s.written & visible,
                       s.escaped & visible, s.returned, t.objects.repeated,
                       tuple(t.calls), t.height, self.cost)

    def describe(self, node):
        at_exit = node == self.unit.node
        block = 1 if at_exit else self.unit.cfg.describe(node)["selectedBlock"]
        if block not in self.after:
            raise Unresolved("no reachable alias point")
        state = self.after[block]
        t = self.transfer
        selected = t.slot(node)
        variables, live = [], []
        for i, (decl, name, scope, start) in enumerate(t.locals):
            visible = (scope == self.unit.bindings.body if at_exit else
                       scope.start_byte <= node.start_byte and node.end_byte <= scope.end_byte
                       and start <= self.ends[block])
            mask = state.bindings[i]
            variables.append(dict(id=i, name=name, declaration=position(decl), visible=visible,
                                  objects=ids(mask), unknown=bool(mask & UNKNOWN),
                                  other=bool(mask & OTHER)))
            if visible and mask & (OBJECTS | UNKNOWN):
                live.append(i)
        pairs = []
        for a, b in combinations(live, 2):
            x, y = state.bindings[a], state.bindings[b]
            if overlaps(x, y, t.objects.parameters):
                if len(pairs) >= 256:
                    raise Limit("alias pair limit exceeded")
                copied = state.copies.get(a, 0) & (1 << b)
                relation = "must" if x == y and (copied or definite(x, t.objects.repeated)) else "may"
                pairs.append(dict(left=a, right=b, relation=relation))
        targets = {key: i for i, key in enumerate(k for k, bit in t.calls.items() if bit & state.calls)}
        calls = [dict(file=f, **position(n)) for f, n in targets]
        events = [event for i, event in enumerate(t.events) if state.events & (1 << i)]
        reasons = sorted(reason for reason, bit in t.reasons.items() if bit & state.issues)
        return dict(complete=not reasons, reasons=reasons,
                    point="exit" if at_exit else "after-statement", selectedBlock=block,
                    selected=selected, variables=variables, objects=t.objects.records,
                    pairs=pairs, mutations=events, effects=t.objects.effects(state), calls=calls,
                    callSites=t.call_sites(state, targets))


class AliasIndex:
    """One snapshot, with a small LRU of CFG states and a larger summary cache."""

    def __init__(self, evaluator, resolver, unit_for, *, max_depth=8, max_calls=64, max_steps=4096):
        if evaluator is not resolver.ev:
            raise ValueError("direct calls belong to a different snapshot")
        if any(type(n) is not int or not 1 <= n <= limit for n, limit in (
                (max_depth, 32), (max_calls, 256), (max_steps, 65536))):
            raise ValueError("invalid alias analysis budget")
        self.ev, self.resolver, self.unit_for = evaluator, resolver, unit_for
        self.max_depth, self.max_calls, self.max_steps = max_depth, max_calls, max_steps
        self._analyses = OrderedDict()
        self._summaries = OrderedDict()
        self.native = OrderedDict()
        self._reports = OrderedDict()
        self._weight = 0

    def _remember(self, key, report):
        # Exit queries recur in editor and PR batches. Retain small answers
        # beyond the lifetime of the more expensive per-block states.
        weight = 1 + sum(len(report[k]) for k in ("variables", "objects", "pairs",
                                                  "mutations", "calls", "callSites"))
        weight += sum(len(item["inputs"]) for item in report["callSites"])
        if weight > 128:
            return
        self._reports[key] = report, weight
        self._weight += weight
        while len(self._reports) > 256 or self._weight > 4096:
            _, (_, old) = self._reports.popitem(last=False)
            self._weight -= old

    def summary(self, target, budget, stack, context):
        key = target.file, target.unit
        cache_key = (*key, context)
        if key in stack:
            raise Unresolved("recursive object call")
        if len(stack) > self.max_depth:
            raise Limit("alias call depth exceeded")
        budget.charge(calls=1)
        if cache_key in self._summaries:
            result = self._summaries[cache_key]
            if any(dep in stack for dep in result.calls):
                raise Unresolved("recursive object call")
            self._summaries.move_to_end(cache_key)
            if len(stack) + result.height > self.max_depth:
                raise Limit("alias call depth exceeded")
            budget.charge(*result.cost)
        else:
            if not context and key in self._analyses:
                analysis = self._analyses[key]
                if any(dep in stack for dep in analysis.transfer.calls):
                    raise Unresolved("recursive object call")
                if len(stack) + analysis.transfer.height > self.max_depth:
                    raise Limit("alias call depth exceeded")
                budget.charge(*analysis.cost)
            else:
                unit = self.unit_for(target.unit, self.ev.language_of(target.file))
                analysis = _Analysis(self, target.file, unit, budget, (*stack, key), context)
            result = analysis.summary()
            self._summaries[cache_key] = result
            if len(self._summaries) > 512:
                self._summaries.popitem(last=False)
        return result

    def describe(self, file: str, node: Node) -> dict:
        try:
            root = self.ev.root_of(file)
            if not root or (root != node and self.ev.exact_node(file, *node.byte_range) != node):
                raise Unresolved("selection outside this snapshot")
            lang = self.ev.language_of(file)
            anchor = enclosing(node)
            unit = self.unit_for(anchor, lang)
            if lang in {"c", "cpp", "rust"}:
                from .native_alias import describe
                return describe(unit, node, index=self, file=file)
            if lang == "sql":
                raise Unresolved("unsupported alias language")
            key = file, anchor
            if node == anchor and key in self._reports:
                self._reports.move_to_end(key)
                return self._reports[key][0]
            if key in self._analyses:
                self._analyses.move_to_end(key)
            else:
                self._analyses[key] = _Analysis(self, file, unit, _Budget(self), (key,))
                if len(self._analyses) > 32:
                    self._analyses.popitem(last=False)
            report = self._analyses[key].describe(node)
            if node == anchor:
                self._remember(key, report)
            return report
        except (ValueError, RecursionError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else "alias nesting limit exceeded"
            return {"complete": False, "reasons": [reason]}
