"""Bounded full-word matching by Thompson states, with no backtracking."""

from collections.abc import Callable


_META = frozenset(r"\.^$[](){}|?*+")
_REPEAT = frozenset("?*+")
_MAX_LENGTH = 128
_MAX_DEPTH = 16
_MAX_STATES = 2 * _MAX_LENGTH


def _require(condition):
    if not condition:
        raise ValueError("unsupported word pattern or pattern limit exceeded")


def _scalar(char):
    return not 0xD800 <= ord(char) <= 0xDFFF


class _Compiler:
    def __init__(self, pattern):
        self.pattern = pattern
        self.pos = 0
        self.epsilon = []
        self.edges = {}

    def peek(self):
        return self.pattern[self.pos] if self.pos < len(self.pattern) else None

    def take(self):
        char = self.peek()
        _require(char is not None)
        self.pos += 1
        return char

    def state(self):
        index = len(self.epsilon)
        _require(index < _MAX_STATES)
        self.epsilon.append([])
        return index

    def escape(self):
        char = self.take()
        _require(char in _META or char == "-")
        return char

    def endpoint(self):
        char = self.take()
        _require(char not in "[]")
        return self.escape() if char == "\\" else char

    def charset(self):
        negative = self.peek() == "^"
        if negative:
            self.take()
        ranges = []
        while self.peek() != "]":
            _require(not self.pattern.startswith(("&&", "--"), self.pos))
            if self.peek() == "-" and ranges:
                _require(self.pattern.startswith("-]", self.pos))
            low = high = self.endpoint()
            if self.peek() == "-" and not self.pattern.startswith("-]", self.pos):
                self.take()
                _require(self.peek() != "-")
                high = self.endpoint()
                _require(low <= high)
            ranges.append((low, high))
        _require(ranges)
        self.take()
        spans = tuple(ranges)
        return lambda char: any(lo <= char <= hi for lo, hi in spans) != negative

    def atom(self, depth):
        char = self.take()
        if char == "(":
            _require(depth < _MAX_DEPTH)
            result = self.choice(depth + 1)
            _require(self.take() == ")")
            return result
        if char == ".":
            def matches(value):
                return value != "\n"
        elif char == "[":
            matches = self.charset()
        else:
            if char == "\\":
                char = self.escape()
            else:
                _require(char not in _META)

            def matches(value):
                return value == char
        start, end = self.state(), self.state()
        self.edges[start] = matches, end
        return start, end

    def term(self, depth):
        return self.quantify(*self.atom(depth))

    def quantify(self, start, end):
        if self.peek() not in _REPEAT:
            return start, end
        op = self.take()
        _require(self.peek() not in _REPEAT)
        entry, exit_state = self.state(), self.state()
        self.epsilon[entry].append(start)
        if op != "+":
            self.epsilon[entry].append(exit_state)
        if op != "?":
            self.epsilon[end].append(start)
        self.epsilon[end].append(exit_state)
        return entry, exit_state

    def sequence(self, depth):
        # Only the entire empty pattern is supported, never a missing operand.
        start, end = self.term(depth)
        while self.peek() not in (None, "|", ")"):
            next_start, next_end = self.term(depth)
            self.epsilon[end].append(next_start)
            end = next_end
        return start, end

    def choice(self, depth):
        start, end = self.sequence(depth)
        while self.peek() == "|":
            self.take()
            right, right_end = self.sequence(depth)
            entry, exit_state = self.state(), self.state()
            self.epsilon[entry].extend((start, right))
            self.epsilon[end].append(exit_state)
            self.epsilon[right_end].append(exit_state)
            start, end = entry, exit_state
        return start, end

    def closure(self, start, accept, enabled=None):
        """Retain only consuming states and acceptance, visiting each state once."""
        pending = [start]
        seen = ready = 0
        while pending:
            state = pending.pop()
            bit = 1 << state
            if seen & bit:
                continue
            seen |= bit
            if state == accept or state in self.edges:
                ready |= bit
            pending.extend(self.epsilon[state])
            if enabled and state in enabled:
                pending.append(enabled[state])
        return ready

    def ready(self, start, accept, *, first=False):
        return self.closure(start, accept)

    def automaton(self):
        """Initial closure, accepting bit and labelled moves for whole words."""
        start, accept = self.choice(0)
        _require(self.peek() is None)
        initial = self.ready(start, accept, first=True)
        final = 1 << accept
        # A transition already includes every following zero-width step.
        moves = {1 << state: (test, self.ready(dest, accept))
                 for state, (test, dest) in self.edges.items()}
        return initial, final, moves

    def build(self):
        initial, final, moves = self.automaton()

        def match(text):
            if type(text) is not str:
                return False
            active = initial
            for char in text:
                if not _scalar(char):
                    return False
                active &= ~final
                following = 0
                while active:
                    bit = active & -active
                    active ^= bit
                    test, target = moves[bit]
                    if test(char):
                        following |= target
                if not following:
                    return False
                active = following
            return bool(active & final)

        return match


def compile_word(pattern: str) -> Callable[[str], bool]:
    """Compile a case-sensitive Unicode scalar pattern for whole strings.

    Dot excludes LF. A literal hyphen may start or end a class. There is no
    normalization, capture, or search mode. Invalid patterns raise ValueError.
    """
    _require(type(pattern) is str and len(pattern) <= _MAX_LENGTH and all(map(_scalar, pattern)))
    if not pattern:
        return lambda text: type(text) is str and text == ""
    return _Compiler(pattern).build()
