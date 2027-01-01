"""Bounded integer sequences with immutable per-cell provenance."""

import re
from dataclasses import dataclass, field
from typing import Protocol

from .decision_errors import Exhausted, Unsupported


class Node(Protocol):
    @property
    def text(self) -> bytes: ...


@dataclass(frozen=True)
class Parameter:
    """A copied parameter has no name in the caller's source namespace."""
    invocation: int
    text: bytes


@dataclass(frozen=True)
class Result:
    initial: tuple[int, ...]
    final: tuple[int, ...]
    index: int | None
    value: int | None
    storage: str
    aliases: tuple[Node, ...]
    origin: tuple[Node, ...]
    writes: tuple[Node, ...]
    allocation: Node
    arguments: tuple[int | None, ...] = ()


@dataclass(frozen=True)
class _Cell:
    value: int
    origin: tuple[Node, ...]

    def via(self, stmt):
        return _Cell(self.value, (stmt,) + self.origin)


@dataclass(eq=False)
class _Array:
    storage: str
    allocation: Node
    cells: list[_Cell]
    aliases: list[Node]
    writes: list[Node] = field(default_factory=list)
    initial: tuple[int, ...] = field(init=False)

    def __post_init__(self):
        self.initial = self.values()

    def values(self):
        return tuple(cell.value for cell in self.cells)

    def index(self, node):
        i = _number(node)
        if i >= len(self.cells):
            raise Unsupported("index out of range")
        return i


_MODES = {
    "c": ("native",), "cpp": ("native",),
    "rust": ("value",), "go": ("value", "shared"),
    **{lang: ("shared",) for lang in (
        "javascript", "typescript", "tsx", "arkts", "java", "python"
    )},
}
_ARITY = {"new": 6, "bind": 5, "write": 5, "read": 4, "observe": 4}


def _text(node):
    raw = getattr(node, "text", None)
    if type(raw) is not bytes:
        raise Unsupported("expected a node with bytes text")
    return raw


def _number(node):
    raw = _text(node)
    if len(raw) > 5 or not re.fullmatch(rb"0|[1-9][0-9]*", raw):
        raise Unsupported("expected canonical decimal")
    n = int(raw)
    if n > 32767:
        raise Unsupported("integer out of range")
    return n


def _bounded(items):
    if type(items) is not tuple or not items:
        raise Unsupported("expected nonempty tuple")
    if len(items) > 64:
        raise Exhausted("tuple limit")


def run(lang, ops) -> Result:
    """Resolve the single terminal read of a closed sequence program."""
    if type(lang) is not str or lang not in _MODES:
        raise Unsupported("unknown language")
    _bounded(ops)
    names: dict[bytes | Parameter, _Array] = {}
    used = 0

    def name(node):
        raw = _text(node)
        if len(raw) > 64:
            raise Exhausted("name length")
        if not re.fullmatch(rb"[A-Za-z_][A-Za-z_0-9]*", raw):
            raise Unsupported("invalid name")
        if lang == "go" and raw in (b"_", b"int"):
            raise Unsupported("reserved Go name")
        return node if isinstance(node, Parameter) else raw

    def lookup(node):
        obj = names.get(name(node))
        if obj is None:
            raise Unsupported("undeclared name")
        return obj

    def reserve(count):
        nonlocal used
        used += count
        if used > 512:
            raise Exhausted("storage limit")

    for pos, op in enumerate(ops):
        if (type(op) is not tuple or not op or type(op[0]) is not str
                or _ARITY.get(op[0]) != len(op)):
            raise Unsupported("invalid operation")
        kind, stmt, target = op[:3]
        if (kind in ("read","observe")) != (pos == len(ops) - 1):
            raise Unsupported("expected one terminal read")
        _text(stmt)
        if kind in ("new", "bind"):
            key = name(target)
            if key in names:
                raise Unsupported("redeclaration")
            if len(names) >= 32:
                raise Exhausted("name count")
            if kind == "new":
                mode, size, literals = op[3:]
                if type(mode) is not str or mode not in _MODES[lang]:
                    raise Unsupported("invalid storage")
                _bounded(literals)
                if size is not None and _number(size) != len(literals):
                    raise Unsupported("size mismatch")
                reserve(len(literals))
                cells = [_Cell(_number(n), (n,)) for n in literals]
                names[key] = _Array(mode, stmt, cells, [target])
            else:
                src = lookup(op[3])
                expected = "infer" if lang == "go" else src.storage
                if type(op[4]) is not str or op[4] != expected:
                    raise Unsupported("invalid binding mode")
                if src.storage == "value":
                    reserve(len(src.cells))
                    cells = [cell.via(stmt) for cell in src.cells]
                    names[key] = _Array(src.storage, stmt, cells, [target])
                else:
                    src.aliases.append(target)
                    names[key] = src
            continue

        obj = lookup(target)
        if kind == "observe":
            values = []
            _bounded(op[3])
            for operand in op[3]:
                if type(operand) is not tuple or len(operand) not in (2,3):
                    raise Unsupported("invalid sequence observation")
                if operand[0]=="cell" and len(operand)==3:
                    row = lookup(operand[1])
                    values.append(row.cells[row.index(operand[2])].value)
                elif operand[0]=="integer" and len(operand)==2:
                    values.append(_number(operand[1]))
                elif operand[0]=="array" and len(operand)==2:
                    lookup(operand[1])
                    values.append(None)
                else:
                    raise Unsupported("unknown sequence operand")
            return Result(obj.initial,obj.values(),None,None,obj.storage,tuple(obj.aliases),(stmt,),
                          tuple(obj.writes),obj.allocation,tuple(values))
        index = obj.index(op[3])
        if kind == "read":
            cell = obj.cells[index]
            return Result(obj.initial, obj.values(), index, cell.value, obj.storage,
                          tuple(obj.aliases), (stmt,) + cell.origin,
                          tuple(obj.writes), obj.allocation)

        rhs = op[4]
        if type(rhs) is tuple:
            if len(rhs) != 2:
                raise Unsupported("invalid cell reference")
            src = lookup(rhs[0])
            cell = src.cells[src.index(rhs[1])]
        else:
            cell = _Cell(_number(rhs), (rhs,))
        obj.cells[index] = cell.via(stmt)
        obj.writes.append(stmt)

    raise AssertionError("unreachable after terminal read")
