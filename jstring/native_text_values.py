"""Finite native drawing texts over a complete box of Boolean inputs."""

from unicodedata import normalize

from .decision_errors import Exhausted, Unsupported
from .predicates import parts


def _need(ok):
    if not ok:
        raise Unsupported("unsupported native text expression")


def _limit(ok):
    if not ok:
        raise Exhausted("native text evaluation limit exceeded")


class _Values:
    common_literals = False

    def __init__(self, lang, count):
        self.lang = lang
        self.universe = (1 << (1 << count)) - 1
        self.flags = {}
        self.locals = {}
        self.evidence = []
        self.steps = 0
        self.expanded = 0

    def spend(self, amount=1):
        self.steps += amount
        _limit(self.steps <= 32768)

    def note(self, role, node):
        _limit(len(self.evidence) < 95)
        self.evidence.append((role, node))

    def enter(self, node, depth):
        _limit(depth <= 32)
        _need(node is not None and not node.has_error and not node.is_missing)
        self.spend(1 + node.child_count)

    def name(self, node):
        _need(node.type == "identifier")
        _limit(node.end_byte - node.start_byte <= 256)
        name = node.text.decode("utf-8")
        _need(name and "\\" not in name and "\x00" not in name)
        if self.lang == "rust":
            _need(not name.startswith("r#"))
            return normalize("NFC", name)
        return name

    def declare(self, node):
        self.enter(node, 0)
        name = self.name(node)
        _need(name not in self.locals and name not in self.flags)
        return name

    def expand(self, size):
        _limit(size <= 1024)
        self.expanded += size
        _limit(self.expanded <= 65536)

    def literal(self, node):
        _need(node.type == "string_literal")
        _limit(node.end_byte - node.start_byte <= 4098)
        raw = node.text
        _need(len(raw) >= 2 and raw[:1] == raw[-1:] == b'"')
        body = raw[1:-1]
        _need(b"\x00" not in body and b"\r" not in body)
        if self.lang != "rust":
            _need(b"\n" not in body and b"??/" not in body)
        if self.common_literals:
            from .text_spelling import decode
            value = decode(raw.decode("utf-8"),self.lang)
        else:
            _need(b'"' not in body and b"\\" not in body)
            value = body.decode("utf-8")
        self.expand(len(value))
        self.note("text literal", node)
        return value

    def condition(self, node, depth):
        self.enter(node, depth)
        if node.type == "identifier":
            name = self.name(node)
            _need(name in self.flags)
            return self.flags[name]
        seq = parts(node)
        if node.type == "parenthesized_expression":
            _need(len(seq) == 3 and seq[0].type == "(" and seq[2].type == ")")
            return self.condition(seq[1], depth + 1)
        if node.type == "unary_expression":
            _need(len(seq) == 2 and seq[0].type == "!")
            return self.universe ^ self.condition(seq[1], depth + 1)
        _need(node.type == "binary_expression" and len(seq) == 3 and seq[1].type in {"&&", "||"})
        left = self.condition(seq[0], depth + 1)
        right = self.condition(seq[2], depth + 1)
        return left & right if seq[1].type == "&&" else left | right

    def block(self, node):
        self.enter(node, 0)
        _need(node.type == "block")
        seq = parts(node)
        _need(len(seq) == 3 and seq[0].type == "{" and seq[2].type == "}")
        return seq[1]

    def branch(self, node, seq):
        if self.lang == "rust":
            _need(node.type == "if_expression" and len(seq) == 4 and seq[0].type == "if"
                  and seq[3].type == "else_clause")
            self.enter(seq[3], 0)
            other = parts(seq[3])
            _need(len(other) == 2 and other[0].type == "else")
            return seq[1], self.block(seq[2]), self.block(other[1])
        _need(node.type == "conditional_expression" and len(seq) == 5
              and seq[1].type == "?" and seq[3].type == ":")
        return seq[0], seq[2], seq[4]

    def text(self, node, depth=0):
        self.enter(node, depth)
        if node.type == "identifier":
            name = self.name(node)
            _need(name in self.locals)
            values = self.locals[name]
            self.spend(len(values))
            for value in values:
                self.expand(len(value))
            return values
        if node.type == "string_literal":
            return {self.literal(node): self.universe}
        seq = parts(node)
        if node.type == "parenthesized_expression":
            _need(len(seq) == 3 and seq[0].type == "(" and seq[2].type == ")")
            return self.text(seq[1], depth + 1)
        if self.lang != "rust" and node.type == "concatenated_string":
            _need(len(seq) >= 2)
            pieces = []
            size = 0
            for child in seq:
                self.enter(child, depth + 1)
                piece = self.literal(child)
                size += len(piece)
                _limit(size <= 1024)
                pieces.append(piece)
            return {"".join(pieces): self.universe}

        test, yes, no = self.branch(node, seq)
        self.note("choice", test)
        mask = self.condition(test, depth + 1)
        result = {}
        # Both arms must be pure, even when a condition is constant on this box.
        for arm, active in ((yes, mask), (no, self.universe ^ mask)):
            values = self.text(arm, depth + 1)
            self.spend(len(values))
            for value, bits in values.items():
                if selected := bits & active:
                    result[value] = result.get(value, 0) | selected
        return result


def evaluate(lang, formals, bindings, node, *, common_literals=False, arguments=None):
    """Return text-to-row masks, syntax evidence, and work for a validated plan."""
    _need(lang in ("c", "cpp", "rust"))
    _limit(len(formals) <= 8 and len(bindings) <= 32)
    state = _Values(lang, len(formals))
    state.common_literals = common_literals
    try:
        for index, param in enumerate(formals):
            name = state.declare(param)
            # Repeated runs of 2**index zeroes followed by that many ones.
            run = 1 << index
            state.flags[name] = (state.universe // ((1 << run) + 1)) << run
            state.note("Boolean parameter", param)
        for local, init in bindings:
            name = state.declare(local)
            state.note("local write", local)
            state.locals[name] = state.text(init)
        values = state.text(node) if arguments is None else [state.text(arg) for arg in arguments]
    except UnicodeDecodeError as exc:
        raise Unsupported("invalid native text encoding") from exc
    return values, tuple(state.evidence), state.steps
