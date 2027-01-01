"""Small counted repetitions and absolute word boundaries for the Thompson engine."""
from .regular_words import _Compiler, _MAX_LENGTH, _MAX_STATES, _REPEAT, _require, _scalar


class _Counted(_Compiler):
    def __init__(self, pattern):
        super().__init__(pattern)
        self.begin = {}
        self.end = {}
        self.costs = {}

    def number(self):
        value = 0
        first = self.pos
        while self.peek() and "0" <= self.peek() <= "9":
            value = 10*value + ord(self.take())-ord("0")
            _require(value<=64)
        _require(self.pos>first)
        return value

    def bounds(self):
        _require(self.take()=="{")
        lo = hi = self.number()
        if self.peek()==",":
            self.take()
            hi = None if self.peek()=="}" else self.number()
        _require(self.take()=="}" and (hi is None or lo<=hi))
        _require(self.peek() not in _REPEAT and self.peek()!="{")
        return lo,hi

    def clone(self, first, stop):
        """Copy a closed fragment before any outer concatenation adds successors."""
        delta = len(self.epsilon)-first
        for state in range(first,stop):
            dest = self.state()
            self.epsilon[dest] = [s+delta for s in self.epsilon[state]]
            if state in self.edges:
                test, target = self.edges[state]
                self.edges[dest] = test,target+delta
                self.costs[dest] = self.costs[state]
            for anchors in (self.begin,self.end):
                if state in anchors:
                    anchors[dest] = anchors[state]+delta
        return delta

    def term(self, depth):
        if self.peek() in ("^","$"):
            table = self.begin if self.take()=="^" else self.end
            entry, exit_state = self.state(),self.state()
            table[entry] = exit_state
            return entry,exit_state
        first, pos = len(self.epsilon), self.pos
        group = self.peek()=="("
        start, end = self.atom(depth)
        if not group:
            self.costs[start] = self.pos-pos
        if self.peek()!="{":
            return self.quantify(start, end)
        lo,hi = self.bounds()
        copies = max(1,lo) if hi is None else hi
        if copies==0:
            empty = self.state()
            return empty,empty
        stop = len(self.epsilon)
        _require(stop+(copies-1)*(stop-first)+2 <= _MAX_STATES)
        offsets = [0]+[self.clone(first,stop) for _ in range(copies-1)]
        entry, exit_state = self.state(),self.state()
        last = entry
        for i, offset in enumerate(offsets):
            if i>=lo:
                self.epsilon[last].append(exit_state)
            self.epsilon[last].append(start+offset)
            last = end+offset
        if hi is None:
            self.epsilon[last].append(start+offsets[-1])
        self.epsilon[last].append(exit_state)
        return entry,exit_state

    def ready(self, start, accept, *, first=False):
        # Before reading the next character the engine discards the final bit.
        # An end assertion may therefore add acceptance, never a consuming edge.
        enabled = self.begin if first else None
        ready = self.closure(start,accept,enabled)
        if self.end and not ready & (1 << accept):
            finish = self.end | self.begin if first else self.end
            ready |= self.closure(start,accept,finish) & (1 << accept)
        return ready


def compile_counted(pattern):
    """Return (full matcher, per-character work bound including duplicated classes)."""
    _require(type(pattern) is str and len(pattern)<=_MAX_LENGTH and all(map(_scalar,pattern)))
    if not pattern:
        return (lambda text: type(text) is str and text==""), 1
    build = _Counted(pattern)
    matcher = build.build()
    return matcher, 1+sum(build.costs.values())
