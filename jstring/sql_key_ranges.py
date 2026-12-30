"""Exact integer-key partitions for a single source-only PostgreSQL WHERE.

For comparison-only predicates, truth is constant between successive
literal cuts. Keep NULL separate from solver failure. No plan is inferred.
"""
from dataclasses import dataclass
import re

from tree_sitter import Node

from .decision_errors import Exhausted, Unsupported, is_strict
from .sql_indexes import _EXCLUDED
from .sql_predicate import _Predicate, _field, _lexical, _query, _tokens
from .sql_projection import _Budget, _Unknown, _WORD, _budget, _name, _need
from .structure import position

_MIN, _MAX = -(2**31), 2**31 - 1
_SITE = "expected one complete single-table WHERE on a non-null integer key"
_LIMIT = "SQL key partition budget exceeded"
_BIND = "expected one declared key in the WHERE condition"
_ASSUMPTIONS = (
    "one PostgreSQL SELECT with standard int4 and Boolean operators, transform_null_equals off",
    "one non-null integer column, every key in the inclusive domain occurs rowsPerKey times, no other keys",
    "only TRUE passes WHERE, no additional row filtering, no physical access plan inferred",
)


@dataclass(frozen=True, slots=True, repr=False)
class KeyRange:
    file: str
    node: Node
    column: str
    low: int
    high: int
    weight: int
    maximum: int


class _Keys(_Predicate):
    _number = re.compile(rb"[+-]?[0-9]{1,10}")


def valid_name(name):
    if type(name) is not str or not 0 < len(name) <= 63 or not name.isascii():
        return False
    token = name.encode()
    return bool(_WORD.fullmatch(token)) and token.lower() not in _EXCLUDED


def _partition(expr, visible, contract):
    low, high = contract.low, contract.high
    key = contract.column.encode()
    marks = {low, high + 1}
    uses, literals = [], []
    tokens = _tokens(expr)
    for token in tokens:
        if token.type == "field":
            ref = _field(token, visible)
            _need(_name(ref) == key, _BIND)
            uses.append(ref)
        elif token.type == "literal":
            raw = token.text
            _need(not raw.startswith(b'"'), _BIND)
            if _Keys._number.fullmatch(raw):
                value = int(raw)
                literals.append(dict(**position(token), value=value))
                if low <= value <= high:
                    marks.update((value, value + 1))
    _need(uses, _BIND)
    _budget(len(literals) <= 64 and len(uses) <= 64 and len(marks) <= 130, _LIMIT)

    # Each constant is isolated from both neighbours. For each nonempty
    # piece one representative suffices, including under NOT and OR.
    cuts = sorted(marks)
    points = [(x,) for x in cuts[:-1]]
    table = _Keys(expr, visible, points, {key: uses[0]}, tokens=tokens)
    result = table.evaluate()
    masks = (result.yes, result.no, table.all ^ (result.yes | result.no))
    found = {}
    counts = {}
    for label, mask in zip(("true", "false", "unknown"), masks, strict=True):
        ranges = []
        for index, (start, end) in enumerate(zip(cuts[:-1], cuts[1:], strict=True)):
            if not mask & (1 << index):
                continue
            if ranges and ranges[-1][1] == start - 1:
                ranges[-1][1] = end - 1
            else:
                ranges.append([start, end - 1])
        found[label] = ranges
        counts[label] = sum(b - a + 1 for a, b in ranges) * contract.weight
    return dict(ranges=found["true"], falseRanges=found["false"], unknownRanges=found["unknown"],
                counts=counts, rows=counts["true"], partitions=len(points),
                comparison="over" if counts["true"] > contract.maximum else "within",
                column=contract.column, references=[position(n) for n in uses], constants=literals,
                minKey=low, maxKey=high, rowsPerKey=contract.weight, maximumRows=contract.maximum)


def describe(ev, file, node, *, contract=None):
    data = dict(kind="sql-key-ranges", **(position(node) if isinstance(node, Node) else {}))
    try:
        _need(type(contract) is KeyRange and isinstance(node, Node) and node.type == "where"
              and contract.file == file and contract.node == node and ev.language_of(file) == "sql"
              and ev.exact_node(file, *node.byte_range) == node, _SITE)
        _need(valid_name(contract.column) and all(type(v) is int for v in (
            contract.low, contract.high, contract.weight, contract.maximum))
            and _MIN <= contract.low <= contract.high <= _MAX and contract.weight > 0
            and (contract.high-contract.low+1)*contract.weight < 2**53
            and 0 <= contract.maximum < 2**53, "invalid integer key domain")
        root = ev.root_of(file)
        _need(root and root.type == "program" and not root.has_error, _SITE)
        source = ev._data[file]
        _budget(len(source) <= 16384 and root.descendant_count <= 1024, _LIMIT)
        _need(b"\0" not in source, _SITE)
        _lexical(root, source, pattern=_Keys._number, low=_MIN, high=_MAX)
        expr, clause, visible = _query(root, node)
        _need(clause == "where", _SITE)
        answer = _partition(expr, visible, contract)
    except (_Unknown, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, _Unknown) else _LIMIT
        if is_strict():
            if isinstance(exc, (_Budget, RecursionError)):
                raise Exhausted(reason) from exc
            raise Unsupported(reason) from exc
        return dict(data, complete=False, status="unknown", reasons=[reason], assumptions=[],
                    rows=None, comparison="unknown", ranges=None, falseRanges=None, unknownRanges=None,
                    counts=None, partitions=None, references=[], constants=[])
    return dict(data, complete=True, status="exact", assumptions=list(_ASSUMPTIONS), reasons=[], **answer)
