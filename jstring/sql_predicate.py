"""Finite PostgreSQL three-valued predicates over explicitly anchored columns."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
import operator
import re

from tree_sitter import Node

from . import acceptance
from .decision_errors import Exhausted, Unsupported, is_strict
from .sql_projection import _Budget, _Unknown, _budget, _items, _kinds, _name, _need, _parts, _reference
from .structure import position


@dataclass(frozen=True, slots=True, repr=False)
class SqlPredicateContract:
    """An exact predicate site, then one column-use identifier and domain per axis."""
    file: str
    node: Node
    columns: tuple[tuple[Node, tuple[int | None, ...]], ...]
    accepted: str | None = None


_SITE = "expected a single-table WHERE clause, complete condition or sole predicate projection"
_DOMAIN = "expected 1 to 4 distinct columns with nonempty, unique small integer or NULL values"
_BIND = "predicate columns must bind exactly to supplied identifier uses"
_LIMIT = "SQL predicate budget exceeded"
_SYNTAX = "unsupported PostgreSQL predicate syntax"
_SORT = "expected a Boolean condition or compatible integer operands"
_NUMBER = re.compile(rb"[+-]?[0-9]{1,5}")
_COMPARISONS = {"=": operator.eq, "!=": operator.ne, "<>": operator.ne,
                ">": operator.gt, "<": operator.lt, ">=": operator.ge, "<=": operator.le}
_ASSUMPTIONS = (
    "one PostgreSQL 18 SELECT with standard int4 and Boolean operators, transform_null_equals off",
    "UTF-8, ordinary identifiers up to 63 bytes, one table with the supplied nullable integer columns",
    "exact Cartesian product in supplied column and value order, last axis varies fastest",
    "SQL NULL in a Boolean result means UNKNOWN, only TRUE passes WHERE",
)


def _lexical(root, data, *, pattern=_NUMBER, low=-32767, high=32767):
    """Check token boundaries. The grammar may expose only the sign below a literal."""
    pending = [(root, 0)]
    end, word = 0, False
    while pending:
        node, depth = pending.pop()
        _budget(depth <= 64, _LIMIT)
        _need(not node.is_missing, _SYNTAX)
        if node.child_count and node.type != "literal":
            pending.extend((n, depth + 1) for n in reversed(node.children))
            continue
        start, kind = node.start_byte, node.type
        _need(end <= start < node.end_byte and not data[end:start].strip(b" \t\r\n\f"), _SYNTAX)
        token = data[start:node.end_byte]
        keyword = kind.startswith("keyword_")
        current = keyword or kind in {"identifier", "literal"}
        _need(not (word and current and start == end), _SYNTAX)
        # PostgreSQL permits user-defined operators ending in +/- after '!'.
        _need(not (start == end and token[:1] in (b"+", b"-") and data[max(0, end-2):end] == b"!="),
              _SYNTAX)
        end, word = node.end_byte, current
        if kind == "comment":
            if data[end:end + 1] == b"\n":
                token = token.removesuffix(b"\r")
            _need(token.startswith(b"--") and b"\n" not in token and b"\r" not in token
                  and (end == len(data) or data[end:end+1] in (b"\n", b"\r")), _SYNTAX)
        elif kind == "marginalia":
            _need(token.startswith(b"/*") and token.endswith(b"*/") and b"/*" not in token[2:-2]
                  and b"*/" not in token[2:-2], _SYNTAX)
        elif keyword:
            _need(token.lower() == kind[8:].encode(), _SYNTAX)
        elif kind == "identifier" or kind == "literal" and token.startswith(b'"'):
            _name(node)
        elif kind == "literal":
            _need(token.lower() in {b"null", b"true", b"false"}
                  or pattern.fullmatch(token) and low <= int(token) <= high, _SYNTAX)
        else:
            _need(not node.is_extra and token == kind.encode(), _SYNTAX)
    _need(not data[end:].strip(b" \t\r\n\f"), _SYNTAX)


def _field(node, visible):
    parts = _parts(node)
    _need(_kinds(parts) in {("identifier",), ("object_reference", ".", "identifier")}, _BIND)
    if len(parts) > 1:
        _need(_reference(parts[0]) in visible, _BIND)
    return parts[-1]


def _query(root, node, *, projection_filter=False):
    top = _parts(root)
    _need(_kinds(top) in {("statement",), ("statement", ";")}, _SITE)
    pair = _parts(top[0])
    _need(_kinds(pair) == ("select", "from"), _SITE)
    query, source = map(_parts, pair)
    _need(_kinds(query) == ("keyword_select", "select_expression") and _kinds(source) in {
        ("keyword_from", "relation"), ("keyword_from", "relation", "where")}, _SITE)
    relation = _parts(source[1])
    _need(_kinds(relation) in {("object_reference",), ("object_reference", "identifier"),
                               ("object_reference", "keyword_as", "identifier")}, _SITE)
    path = _reference(relation[0])
    visible = {path, path[-1:]} if len(relation) == 1 else {(_name(relation[-1]),)}
    terms = _items(_parts(query[1]), "term")
    for term in terms:
        parts = _parts(term)
        _need(parts and parts[0] == term.child_by_field_name("value")
              and _kinds(parts[1:]) in {(), ("identifier",), ("keyword_as", "identifier")}, _SITE)
        value = parts[0]
        if projection_filter:
            _need(len(terms) == 1 and value == node, _SITE)
            return value, source[2] if len(source) == 3 else None, visible
        if len(source) == 2:
            _need(len(terms) == 1 and value == node, _SITE)
            return value, "select", visible
        # The projection is outside the WHERE table. Exclude other query
        # scopes, expressions with their own evaluation, and dynamic sources.
        if value.type == "field":
            _field(value, visible)
        elif value.type == "all_fields":
            _need(len(parts) == 1 and value.text == b"*", _SITE)
        else:
            _need(value.type == "literal", _SITE)
    where = _parts(source[2])
    _need(len(where) == 2 and where[0].type == "keyword_where" and node in (source[2], where[1]), _SITE)
    return where[1], "where", visible


def _box(ev, file, expr, contract):
    axes = contract.columns
    _need(type(axes) is tuple and 1 <= len(axes) <= 4, _DOMAIN)
    size, columns, anchors, domains = 1, [], {}, []
    for index, axis in enumerate(axes):
        _need(type(axis) is tuple and len(axis) == 2, _DOMAIN)
        slot, values = axis
        _need(isinstance(slot, Node) and slot.type == "identifier"
              and expr.start_byte <= slot.start_byte < slot.end_byte <= expr.end_byte
              and ev.exact_node(file, *slot.byte_range) == slot
              and slot.parent and slot.parent.type == "field"
              and slot.parent.child_by_field_name("name") == slot, _BIND)
        key = _name(slot)
        _need(key not in anchors, _DOMAIN)
        _need(type(values) is tuple and 1 <= len(values) <= 256
              and all(v is None or type(v) is int and -32767 <= v <= 32767 for v in values)
              and len(set(values)) == len(values), _DOMAIN)
        size *= len(values)
        _budget(size <= 256, _LIMIT)
        anchors[key] = slot
        domains.append(values)
        columns.append(dict(index=index, reference=position(slot), sort="integer", values=list(values)))
    return list(product(*domains)), columns, anchors


@dataclass(frozen=True, slots=True)
class _Truth:
    """Two disjoint bit sets. Points in neither set have SQL truth UNKNOWN."""
    yes: int
    no: int

    def __and__(self, other):
        return _Truth(self.yes & other.yes, self.no | other.no)

    def __or__(self, other):
        return _Truth(self.yes | other.yes, self.no & other.no)

    def __invert__(self):
        return _Truth(self.no, self.yes)


def _boolean(value):
    if value is None:  # bare NULL in Boolean context
        return _Truth(0, 0)
    _need(isinstance(value, _Truth), _SORT)
    return value


def _tokens(expr):
    # Flatten only approved expression shapes. The multi-dialect grammar
    # associates NOT and IS differently from PostgreSQL in some positions.
    pending, tokens = [(expr, 0)], []
    while pending:
        node, depth = pending.pop()
        _budget(depth <= 24 and len(tokens) < 256, _LIMIT)
        if node.type in {"field", "literal"} or not node.child_count:
            tokens.append(node)
            continue
        _need(node.type in {"binary_expression", "unary_expression", "parenthesized_expression",
                            "between_expression", "list", "not_in", "is_not", "distinct_from", "not_distinct_from"},
              _SYNTAX)
        pending.extend((n, depth + 1) for n in reversed(_parts(node)))
    return tokens


class _Predicate:
    """Vector operations over one bounded Cartesian product, in PG precedence."""

    _number = _NUMBER

    def __init__(self, expr, visible, points, anchors, *, tokens=None):
        self.tokens = _tokens(expr) if tokens is None else tokens
        self.visible = visible
        self.index = 0
        self.size = len(points)
        self.all = (1 << self.size) - 1
        self.columns = dict(zip(anchors, zip(*points)))
        self.needed = set(anchors.values())

    def _peek(self):
        return self.tokens[self.index].type if self.index < len(self.tokens) else None

    def _pop(self):
        _need(self.index < len(self.tokens), _SYNTAX)
        t = self.tokens[self.index]
        self.index += 1
        return t

    def _take(self, kind):
        if self._peek() != kind:
            return False
        self.index += 1
        return True

    def _integer(self, value):
        if value is None:
            return (None,) * self.size
        _need(type(value) is tuple, _SORT)
        return value

    def _atom(self):
        if self._take("("):
            value = self._or()
            _need(self._take(")"), _SYNTAX)
            return value
        node = self._pop()
        _need(node.type in {"literal", "field"}, _SYNTAX)
        if node.type == "field" or node.text.startswith(b'"'):
            name = _field(node, self.visible) if node.type == "field" else node
            key = _name(name)
            _need(key in self.columns, _BIND)
            self.needed.discard(name)
            return self.columns[key]
        token = node.text.lower()
        if token == b"null":
            return None
        if token == b"true":
            return _Truth(self.all, 0)
        if token == b"false":
            return _Truth(0, self.all)
        _need(self._number.fullmatch(token), _SYNTAX)
        return (int(token),) * self.size

    def _compare(self, left, op, right):
        xs, ys = self._integer(left), self._integer(right)
        yes = no = 0
        for index, (x, y) in enumerate(zip(xs, ys)):
            if op == "distinct":
                hit = x != y
            elif x is None or y is None:
                continue
            else:
                hit = _COMPARISONS[op](x, y)
            if hit:
                yes |= 1 << index
            else:
                no |= 1 << index
        return _Truth(yes, no)

    def _comparison(self):
        value = self._atom()
        negate = self._take("keyword_not")
        if self._take("keyword_in"):
            _need(self._take("("), _SYNTAX)
            result = self._compare(value, "=", self._atom())
            length = 1
            while self._take(","):
                length += 1
                _budget(length <= 64, _LIMIT)
                result = result | self._compare(value, "=", self._atom())
            _need(self._take(")"), _SYNTAX)
        elif self._take("keyword_between"):
            low = self._compare(value, ">=", self._atom())
            _need(self._take("keyword_and"), _SYNTAX)
            result = low & self._compare(value, "<=", self._atom())
        else:
            _need(not negate, _SYNTAX)
            if self._peek() in _COMPARISONS:
                return self._compare(value, self._pop().type, self._atom())
            return value
        return ~result if negate else result

    def _is(self):
        value = self._comparison()
        if not self._take("keyword_is"):
            return value
        negate = self._take("keyword_not")
        if self._take("keyword_distinct"):
            _need(self._take("keyword_from"), _SYNTAX)
            result = self._compare(value, "distinct", self._atom())
        else:
            target = self._pop().text.lower()
            _need(target in {b"null", b"true", b"false", b"unknown"}, _SYNTAX)
            if target == b"null" and type(value) is tuple:
                hits = sum(1 << i for i, x in enumerate(value) if x is None)
            else:
                bits = _boolean(value)
                hits = {b"true": bits.yes, b"false": bits.no}.get(target, self.all ^ (bits.yes | bits.no))
            result = _Truth(hits, self.all ^ hits)
        return ~result if negate else result

    def _not(self):
        times = 0
        while self._take("keyword_not"):
            times += 1
            _budget(times <= 24, _LIMIT)
        v = self._is()
        if not times:
            return v
        bits = _boolean(v)
        return ~bits if times % 2 else bits

    def _and(self):
        value = self._not()
        while self._take("keyword_and"):
            value = _boolean(value) & _boolean(self._not())
        return value

    def _or(self):
        value = self._and()
        while self._take("keyword_or"):
            value = _boolean(value) | _boolean(self._and())
        return value

    def evaluate(self):
        result = _boolean(self._or())
        _need(self.index == len(self.tokens), _SYNTAX)
        _need(not self.needed, _BIND)
        return result


def _table(points, result):
    n = len(points)
    masks = {"true": result.yes, "false": result.no,
             "unknown": ((1 << n) - 1) ^ (result.yes | result.no)}
    fields = {}
    for label, mask in masks.items():
        fields[label + "Bits"] = format(mask, f"0{n}b")[::-1]
        fields[label + "Witness"] = list(points[(mask & -mask).bit_length() - 1]) if mask else None
    counts = {k: v.bit_count() for k, v in masks.items()}
    verdict = next(("always-" + k for k, count in counts.items() if count == n), "mixed")
    return dict(verdict=verdict, counts=counts, **fields)


def describe(flow, file, node, unit, *, contract: SqlPredicateContract | None = None):
    """Return an exact three-way partition, or withhold all table fields."""
    site = position(node) if isinstance(node, Node) else {}
    data = dict(kind="sql-predicate", **site)
    try:
        _need(type(contract) is SqlPredicateContract and type(file) is str and 0 < len(file) <= 512
              and type(contract.file) is str and contract.file == file and isinstance(node, Node)
              and isinstance(contract.node, Node) and contract.node == node, _SITE)
        ev = flow.ev
        root = ev.root_of(file)
        _need(root and root.type == "program" and not root.has_error and getattr(unit, "node", None) == root
              and unit.lang == ev.language_of(file) == "sql"
              and ev.exact_node(file, *node.byte_range) == node, _SITE)
        source = ev._data[file]
        _budget(len(source) <= 16384 and root.descendant_count <= 1024, _LIMIT)
        _need(b"\0" not in source, _SYNTAX)
        _lexical(root, source)
        expr, clause, visible = _query(root, node)
        points, columns, anchors = _box(ev, file, expr, contract)
        if contract.accepted is not None:
            _need(acceptance.valid(contract.accepted, len(points)), "expected one acceptance bit per input")
        result = _Predicate(expr, visible, points, anchors).evaluate()
        if contract.accepted is not None:
            data["acceptance"] = acceptance.compare(points, result.yes, contract.accepted)
    except (_Unknown, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, _Unknown) else _LIMIT
        if is_strict():
            if isinstance(exc, (RecursionError, _Budget)):
                raise Exhausted(reason) from exc
            raise Unsupported(reason) from exc
        return dict(data, complete=False, status="unknown", verdict="unknown", reasons=[reason],
                    assumptions=[], inputs=None, counts=None, clause=None, passed=None, columns=[],
                    trueBits=None, falseBits=None, unknownBits=None,
                    trueWitness=None, falseWitness=None, unknownWitness=None)
    return dict(data, complete=True, status="exact", reasons=[], assumptions=list(_ASSUMPTIONS),
                clause=clause, inputs=len(points), columns=columns,
                passed=result.yes.bit_count() if clause == "where" else None, **_table(points, result))
