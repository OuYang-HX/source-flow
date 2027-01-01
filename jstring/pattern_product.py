"""Exact differences between two regular languages under the whole-word dialects."""
from collections import deque

from .counted_words import _Counted
from .decision_errors import Exhausted
from .regular_words import _Compiler, _MAX_LENGTH, _require, _scalar

STATES = 4096
WORK = 1_048_576


class Budget:
    def __init__(self):
        self.left = WORK

    def spend(self,amount):
        self.left -= amount
        if self.left < 0:
            raise Exhausted("pattern comparison work limit exceeded")


def _graph(pattern,dialect):
    _require(dialect in ("pattern","counted") and type(pattern) is str
             and len(pattern)<=_MAX_LENGTH and all(map(_scalar,pattern)))
    if not pattern:
        return 1,1,{}
    return (_Counted if dialect=="counted" else _Compiler)(pattern).automaton()


def _letters(a,b):
    # A label is constant until an endpoint of a character range, the
    # successor of an endpoint or LF for dot. Including syntax characters
    # adds redundant intervals but never merges two distinguishable letters.
    cuts = {0,10,11,0xe000}
    for c in a+b:
        cuts.add(ord(c))
        cuts.add(ord(c)+1)
    return tuple(chr(k) for k in sorted(cuts) if k<=0x10ffff and not 0xd800<=k<=0xdfff)


def _move(graph,state,char):
    _,final,edges = graph
    pending = state & ~final
    after = 0
    while pending:
        bit = pending & -pending
        pending ^= bit
        test,target = edges[bit]
        if test(char):
            after |= target
    return after


def compare(actual,expected,*,dialect="counted",budget=None):
    """Shortest scalar lengths in actual minus expected, then expected minus actual.

    None denotes an empty difference only after the reachable product is
    exhausted. A zero-length distinguishing word is valid evidence.
    """
    a,b = _graph(actual,dialect),_graph(expected,dialect)
    letters = _letters(actual,expected)
    if budget is None:
        budget = Budget()
    start = a[0],b[0]
    queue = deque([(start,0)])
    seen = {start}
    excess = missing = None
    while queue:
        (x,y),length = queue.popleft()
        if bool(x&a[1])!=bool(y&b[1]):
            if x&a[1] and excess is None:
                excess = length
            if y&b[1] and missing is None:
                missing = length
            if excess is not None and missing is not None:
                break
        budget.spend(len(letters)*(1+x.bit_count()+y.bit_count()))
        for c in letters:
            dest = _move(a,x,c),_move(b,y,c)
            if dest not in seen:
                if len(seen)>=STATES:
                    raise Exhausted("pattern product state limit exceeded")
                seen.add(dest)
                queue.append((dest,length+1))
    return excess,missing
