"""Search a bounded Unicode pattern with Thompson states, retaining only class masks."""
from .counted_words import _Counted
from .decision_errors import Unsupported
from .regular_words import _MAX_LENGTH, _META, _require
from .shape_schema import limit, need

MAX_PATTERNS = 32
WORK = 262144
_LINE = frozenset("\r\n\u2028\u2029")
_SPACE = frozenset("\t\v\f \r\n\u00a0\u1680\u2028\u2029\u202f\u205f\u3000\ufeff") | frozenset(
    map(chr,range(0x2000,0x200b)))
_ESC = {"r":"\r","n":"\n","t":"\t","v":"\v","f":"\f"}
_CLASS = {
    "s": _SPACE.__contains__,
    "w": lambda ch: ch=="_" or ch.isascii() and ch.isalnum(),
    "d": lambda ch: "0"<=ch<="9",
}


class _Search(_Counted):
    def choice(self, depth):
        head,tail = super().choice(depth)
        if depth:
            return head,tail
        # Two extra any-scalar loops allow arbitrary prefix and suffix.
        # Unlike a textual .* wrapper, they include all four line terminators
        # and keep start and end assertions tied to the original input.
        entry,rest,final = self.state(),self.state(),self.state()
        self.edges[entry] = (lambda c: True),entry
        self.epsilon[entry].append(head)
        self.epsilon[tail].append(rest)
        self.edges[rest] = (lambda c: True),rest
        self.epsilon[rest].append(final)
        return entry,final

    def escape(self):
        ch = self.take()
        _require(ch in _META or ch=="/" or ch in _ESC)
        return _ESC.get(ch,ch)

    def endpoint(self):
        if self.pattern.startswith("\\-",self.pos):
            self.pos += 2
            return "-"
        return super().endpoint()

    def atom(self, depth):
        if self.peek()==".":
            self.take()
            def test(ch):
                return ch not in _LINE
        elif self.peek()=="\\" and self.pattern[self.pos+1:self.pos+2].lower() in _CLASS:
            self.take()
            name = self.take()
            _require(name.isascii())
            positive = _CLASS[name.lower()]
            invert = name.isupper()
            def test(ch):
                return positive(ch)!=invert
        else:
            return super().atom(depth)
        start,end = self.state(),self.state()
        self.edges[start] = test,end
        return start,end


def compile_search(pattern):
    need(type(pattern) is str)
    limit(len(pattern)<=_MAX_LENGTH)
    if not pattern:
        return (lambda text: True),1
    builder = _Search(pattern)
    try:
        matcher = builder.build()
    except ValueError as exc:
        raise Unsupported("unsupported pattern or state limit") from exc
    return matcher,3+sum(builder.costs.values())


class Patterns:
    def __init__(self, replay):
        self.replay = replay
        self.names = {}
        self.tests = []

    def register(self, value):
        need(type(value) is str)
        if value not in self.names:
            limit(len(self.names)<MAX_PATTERNS)
            if self.replay:
                need(value in {"p"+str(i) for i in range(MAX_PATTERNS)})
                self.names[value] = value
            else:
                self.names[value] = "p"+str(len(self.tests))
                self.tests.append(compile_search(value))
        return self.names[value]

    def project(self, fields):
        # Both keys and string leaves have one number per distinct string.
        # Charge the full cross product before running any search.
        limit(sum(cost for _,cost in self.tests)*sum(1+len(v) for v in fields)<=WORK)
        return [sum(1<<i for i,(match,_) in enumerate(self.tests) if match(value)) for value in fields]

    def bind(self, masks, count):
        size = len(self.names)
        need(set(self.names.values())=={"p"+str(i) for i in range(size)})
        need(type(masks) is list and len(masks)==count and
             all(type(row) is int and 0<=row<1<<size for row in masks))
        self.masks = masks

    def matches(self, number, pattern):
        return self.masks[number] & (1<<int(pattern[1:]))
