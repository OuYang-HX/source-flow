"""Ordered index prefixes for one declared table and a final SELECT.

This model checks syntactic candidate ranges. It deliberately has no
connection to a database, statistics, optimizer or runtime row counts.
"""
from dataclasses import dataclass

from tree_sitter import Node

from .sql_indexes import (_COMMENTS, _LIMIT, _Unknown, _columns, _keys, _kinds, _need,
                          _reference, _tokens)
from .structure import position

_LO, _HI = -(1 << 31), (1 << 31) - 1
_CAP = "ordered prefix budget exceeded"
_GRAMMAR = "expected one declared table, simple indexes and a final SELECT * FROM table WHERE predicate"
_COLUMNS = "expected non-null int columns"
_PREDICATE = "expected integer ranges over simple unqualified fields"
_REVERSE = {"=": "=", "<": ">", ">": "<", "<=": ">=", ">=": "<="}


@dataclass(frozen=True, slots=True)
class Access:
    file: str
    node: Node


def _statements(root):
    parts, separated = [], True
    for item in root.children:
        if item.type in _COMMENTS:
            continue
        if item.type == ";":
            _need(not separated, _GRAMMAR)
            separated = True
            continue
        _need(separated and item.type == "statement", _GRAMMAR)
        _need(len(parts) < 18, _CAP)
        parts.append(item)
        separated = False
    _need(len(parts) >= 2, _GRAMMAR)
    return parts


def _table(stmt):
    _need(_kinds(stmt.children) == ("create_table",), _GRAMMAR)
    parts = stmt.child(0).children
    _need(_kinds(parts) == ("keyword_create", "keyword_table", "object_reference",
                            "column_definitions"), _GRAMMAR)
    name, identifier = _reference(parts[2])
    columns = _columns(parts[3])
    # This model takes only explicit indexes. A declaration that implies
    # another index cannot silently become a no-index answer.
    for col in parts[3].named_children:
        _need(col.type == "column_definition" and
              _kinds(col.children) == ("identifier", "int", "keyword_not", "keyword_null"), _COLUMNS)
    return name, identifier, columns


def _indexes(parts, name, columns):
    names = {name[1]}
    results = []
    for item in parts:
        _need(_kinds(item.children) == ("create_index",), _GRAMMAR)
        children = item.child(0).children
        labels = _kinds(children)
        _need(labels in {("keyword_create", "keyword_index", "identifier", "keyword_on",
                         "object_reference", "index_fields"),
                        ("keyword_create", "keyword_unique", "keyword_index", "identifier",
                         "keyword_on", "object_reference", "index_fields")}, _GRAMMAR)
        table, _ = _reference(children[-2])
        label = children[-4].text.lower()
        _need(table == name and label not in names, "unknown table or repeated relation")
        names.add(label)
        fields = children[-1]
        _keys(fields, columns, index=True)
        keys = tuple(n.child(0).text.lower() for n in fields.named_children)
        results.append((keys, children[-4]))
    return results


def _select(stmt, table, node):
    _need(_kinds(stmt.children) == ("select", "from"), _GRAMMAR)
    head, source = stmt.children
    _need(_kinds(head.children) == ("keyword_select", "select_expression") and
          _kinds(head.child(1).children) == ("term",) and
          _kinds(head.child(1).child(0).children) == ("all_fields",) and
          head.child(1).child(0).child(0).text == b"*", _GRAMMAR)
    _need(_kinds(source.children) == ("keyword_from", "relation", "where") and
          _kinds(source.child(1).children) == ("object_reference",), _GRAMMAR)
    target, identifier = _reference(source.child(1).child(0))
    _need(target == table and identifier == node, "select the declared table reference in FROM")
    where = source.child(2)
    _need(len(where.children) == 2 and where.child(0).type == "keyword_where", _GRAMMAR)
    return where.child(1)


def _intersect(left, right):
    out = left.copy()
    for col, (low, high) in right.items():
        a, b = out.get(col, (_LO, _HI))
        if max(a, low) > min(b, high):
            return None
        out[col] = max(a, low), min(b, high)
    return out


class _Branches:
    """Conjunction is intersection. Disjunction preserves written branch order."""

    def __init__(self, columns):
        self.columns = columns
        self.work = 384
        self.atoms = []

    def atom(self, left, op, right, site):
        _need(op in _REVERSE, _PREDICATE)
        if left.type == "literal":
            left, right, op = right, left, _REVERSE[op]
        _need(left.type == "field" and _kinds(left.children) == ("identifier",)
              and right.type == "literal" and not right.child_count, _PREDICATE)
        col = left.child(0).text.lower()
        _need(col in self.columns, "field not in the declared table")
        value = int(right.text)
        _need(0 <= value <= _HI, "constant outside the int domain")
        bounds = {"=": (value, value), "<": (_LO, value-1), "<=": (_LO, value),
                  ">": (value+1, _HI), ">=": (value, _HI)}[op]
        _need(len(self.atoms) < 48, _CAP)
        self.atoms.append(site)
        return [{col: bounds}] if bounds[0] <= bounds[1] else []

    def solve(self, node, level=0):
        _need(level <= 32, _CAP)
        parts = node.children
        if node.type == "parenthesized_expression":
            _need(len(parts) == 3 and parts[0].type == "(" and parts[2].type == ")", _PREDICATE)
            return self.solve(parts[1], level + 1)
        _need(node.type == "binary_expression" and len(parts) == 3, _PREDICATE)
        left, token, right = parts
        op = token.type
        if op not in ("keyword_and", "keyword_or"):
            return self.atom(left, op, right, node)
        # Only accept the ordinary AND-before-OR shape or explicit grouping.
        if op == "keyword_and":
            for branch in (left, right):
                _need(branch.type != "binary_expression" or branch.child_count == 3 and
                      branch.child(1).type != "keyword_or", "ambiguous Boolean grouping")
        a, b = self.solve(left, level + 1), self.solve(right, level + 1)
        self.work -= len(a)*len(b) if op == "keyword_and" else len(a)+len(b)
        _need(self.work >= 0, _CAP)
        if op == "keyword_or":
            rows = a+b
        else:
            rows = [row for x in a for y in b if (row := _intersect(x, y)) is not None]
        _need(len(rows) <= 32, _CAP)
        return rows


def _prefix(keys, branch):
    size = 0
    for key in keys:
        span = branch.get(key)
        if span is None or span == (_LO, _HI):
            break
        size += 1
        if span[0] != span[1]:
            break
    return size


def describe(ev, file, node, *, contract=None):
    from .sql_range_work import RangeWork, count
    measured = type(contract) is RangeWork
    result = dict(kind="ordered-index-range" if measured else "ordered-index-prefix",
                  complete=False, comparison="unknown", reasons=[],
                  prefixes=[], candidates=[], assumptions=[], evidence=[])
    try:
        _need((type(contract) is Access or measured) and type(file) is str and len(file) <= 512
              and type(contract.file) is str and file == contract.file and contract.node == node
              and isinstance(node, Node) and node.type == "identifier" and ev.language_of(file) == "sql"
              and ev.exact_node(file, *node.byte_range) == node, "expected a SQL table identifier")
        root = ev.root_of(file)
        _need(root and root.type == "program" and not root.has_error, _GRAMMAR)
        raw = ev._data[file]
        _need(len(raw) <= 16384 and root.descendant_count <= 4096, _CAP)
        _need(b"\0" not in raw, _GRAMMAR)
        _tokens(root, raw, query=True)
        parts = _statements(root)
        table, name, columns = _table(parts[0])
        indexes = _indexes(parts[1:-1], table, columns)
        predicate = _select(parts[-1], table, node)
        solver = _Branches(columns)
        branches = solver.solve(predicate)
        if measured:
            work = count(contract, columns, indexes, branches)
    except (_Unknown, RecursionError) as error:
        limited = isinstance(error, RecursionError) or str(error) in (_LIMIT, _CAP)
        return dict(result, reasons=[_CAP if limited else str(error)],
                    status="exhausted" if limited else "unsupported")

    def source(role, n):
        return dict(file=file, role=role, **position(n))

    evidence = [source("table", name), source("reference", node)]
    evidence.extend(source("index", n) for _, n in indexes)
    evidence.extend(source("comparison", n) for n in solver.atoms)
    if measured:
        result.update(work)
        return dict(result, complete=True, status="solved", evidence=evidence,
                    assumptions=["every combination of non-null int values has rowsPerTuple rows",
                                 "one declared ordered index, equality prefix then at most one range",
                                 "one scan per feasible disjunct, residuals do not shrink scan intervals",
                                 "threshold compares distinct scanned rows, no actual execution plan inferred"])
    candidates = [[_prefix(keys, branch) for keys, _ in indexes] for branch in branches]
    best = [max(row, default=0) for row in candidates]
    outcome = "empty" if not best else "covered" if all(best) else "uncovered"
    return dict(result, complete=True, status="solved", comparison=outcome, evidence=evidence,
                prefixes=best, candidates=candidates,
                assumptions=["closed declared schema with non-null int columns and explicit ordered indexes",
                             "signed 32-bit integers compared with unsigned decimal literals in range",
                             "one independent search per feasible disjunct using a leading key range",
                             "no cost, selectivity, skip scan or execution plan inference"])
