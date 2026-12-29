"""On-demand Boolean partitions of a residual first-use graph.

The ordinary walk overapproximates first reads and possible unread stops.
Only refine ambiguous sets. A branch on an unknown Boolean forks on first
access to its binding. At writes, replace that binding's two-bit tag. A CFG
join need not forget the distinctions used by later tests.
"""
from __future__ import annotations

from .uses import _Unknown, _require, _describe

_MAX_STATES = 512
_MAX_SLOTS = 64


class _Split(Exception):
    pass


class _Partition:
    def __init__(self, query):
        self.query = query
        self.ir = query.ir
        self.observing = False
        self.first, self.stops = set(), set()
        self.remaining = _MAX_STATES
        self.state = 0

    def _reserve(self):
        self.query._charge()
        self.remaining -= 1
        _require(self.remaining >= 0, "Boolean state limit exceeded")

    def read(self, slot):
        shift = self.ir.slots[slot] * 2
        value = (self.state >> shift) & 3
        if value == 0:
            raise _Split(shift)
        return value == 2

    def _step(self, block, begin, state, end=None):
        """Yield all successor blocks, or states just before the selected write."""
        query = self.query
        code = self.ir.code[block]
        todo = [(begin, state)]
        while todo:
            self._reserve()
            index, state = todo.pop()
            truth = None
            while index < len(code) and index != end:
                ins = code[index]
                self.state = state
                try:
                    expr = query._instruction(block, ins)
                except _Split as split:
                    shift, = split.args
                    todo.extend((index, state | (tag << shift)) for tag in (1, 2))
                    break
                if self.observing:
                    self.first.update(expr.first)
                    if not expr.unread:
                        break
                    if ins.slot == query.slot:
                        write = query.writes[block, ins.action.target]
                        self.stops.add(("overwrite", block, write["id"]))
                        break
                if ins.slot is not None:
                    shift = self.ir.slots[ins.slot] * 2
                    state &= ~(3 << shift)
                    if expr.kind == "boolean" and len(expr.unread) == 1:
                        state |= (2 if True in expr.unread else 1) << shift
                if ins.action.kind == "test":
                    truth = expr.unread
                index += 1
            else:
                if end is not None:
                    yield block, state
                else:
                    for target in query._edges(block, truth):
                        yield target, state

    def _entries(self, start, index):
        """Restrict incoming valuations without assuming a single loop visit."""
        reverse = [[] for _ in self.ir.succ]
        for block, edges in enumerate(self.ir.succ):
            self.query._charge(1 + len(edges))
            for dst, _ in edges:
                reverse[dst].append(block)
        wanted = {start}
        pending = [start]
        while pending:
            for parent in reverse[pending.pop()]:
                if parent == start:
                    # A later execution may reach the definition with a
                    # different valuation. Begin with the full domain.
                    return {0}
                if parent not in wanted:
                    wanted.add(parent)
                    pending.append(parent)
        todo, seen, result = [(0, 0)], set(), set()
        while todo:
            block, state = todo.pop()
            if (block, state) in seen:
                continue
            seen.add((block, state))
            if block == start:
                result.update(v for _, v in self._step(block, 0, state, index))
            else:
                todo.extend((dst, v) for dst, v in self._step(block, 0, state) if dst in wanted)
        _require(result, "no reachable write in Boolean partition")
        return result

    def collect(self, start, index):
        inputs = self._entries(start, index)
        self.observing = True
        todo = [(start, index + 1, value, False) for value in sorted(inputs)]
        active, finished = set(), set()
        while todo:
            self.query._charge()
            block, offset, value, leaving = todo.pop()
            key = block, offset, value
            if leaving:
                active.remove(key)
                finished.add(key)
            elif key in active:
                self.stops.add(("cycle", block, None))
            elif block == 1:
                self.stops.add(("exit", 1, None))
            elif key not in finished:
                active.add(key)
                todo.append((*key, True))
                todo.extend((dst, 0, word, False) for dst, word in self._step(block, offset, value))


def refine(query, block, index, first, stops):
    """A failed refinement cannot replace or truncate the initial overapproximation."""
    if len(query.ir.slots) > _MAX_SLOTS or len(query.ir.code) > 128:
        return first, stops
    solver = query.partition = _Partition(query)
    try:
        solver.collect(block, index)
        if ((solver.first or solver.stops) and solver.first <= first and solver.stops <= stops):
            return solver.first, solver.stops
    except _Unknown:
        pass
    finally:
        query.partition = None
    return first, stops


def describe(flow, file, node, unit):
    """Refine correlated Booleans on demand, retaining the original proof shape."""
    if unit.lang in {"javascript", "typescript", "tsx", "arkts"}:
        from .ecma_paths import describe as ecma_paths
        return ecma_paths(flow, file, node, unit)
    return _describe(flow, file, node, unit, refinement=refine)
