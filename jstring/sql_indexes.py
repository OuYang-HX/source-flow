"""Count source declarations in a closed, single-file teaching DDL fragment.

PostgreSQL-style lexical identity only. Neither an execution model nor a
catalog is used. Only a caller-supplied contract enables a size comparison.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from tree_sitter import Node

from .structure import position


@dataclass(frozen=True, slots=True, repr=False)
class IndexContract:
    """Assumed rows, inclusive large-table threshold, inclusive explicit cap."""

    file: str
    table: Node
    rows: int
    large_at: int
    max_explicit: int


_IDENTIFIER = re.compile(rb"[a-zA-Z_][a-zA-Z_0-9]{0,62}")
# Conservative exclusions based on PostgreSQL 18 Appendix C. A multi-dialect
# grammar may accept these even when unquoted PostgreSQL names are ambiguous.
_EXCLUDED = frozenset(b"""
all analyse analyze and any array as asc asymmetric authorization binary both case
cast char character check collate collation column concurrently constraint create
cross current_catalog current_date current_role current_schema current_time
current_timestamp current_user day default deferrable desc distinct do else end
except false fetch filter for foreign freeze from full grant group having hour
ilike in initially inner intersect into is isnull join lateral leading left like
limit localtime localtimestamp minute month natural not notnull null offset on
only or order outer over overlaps placing precision primary references returning
right second select session_user similar some symmetric system_user table
tablesample then to trailing true union unique user using variadic varying verbose
when where window with within without year
""".split())
_SPACE = b" \t\r\n\f"
_COMMENTS = {"comment", "marginalia"}
_LIMIT = "SQL declaration budget exceeded"


class _Unknown(Exception):
    pass


def _need(ok, reason="unsupported SQL declaration"):
    if not ok:
        raise _Unknown(reason)


def _kinds(nodes):
    return tuple(child.type for child in nodes)


def _tokens(root, raw, *, query=False):
    """Check syntax leaves and every gap, including bytes outside the root."""
    pending, end, previous_word = [root], 0, False
    while pending:
        node = pending.pop()
        _need(not node.is_missing)
        if node.child_count:
            _need(node.type != "identifier")
            for child in reversed(node.children):
                if child.type in _COMMENTS:
                    _need(node == root, "unsupported comment location")
                pending.append(child)
            continue
        gap = raw[end:node.start_byte]
        _need(end <= node.start_byte < node.end_byte and not gap.strip(_SPACE))
        token, end = raw[node.start_byte:node.end_byte], node.end_byte
        kind = node.type
        word = kind == "identifier" or kind.startswith("keyword_") or (query and kind == "literal")
        _need(not (word and previous_word and not gap), "ambiguous SQL token boundary")
        previous_word = word
        if kind in _COMMENTS:
            if kind == "comment":
                _need(token.startswith(b"--") and b"\r" not in token and b"\n" not in token
                      and (end == len(raw) or raw[end:end + 1] in (b"\n", b"\r")))
            else:
                _need(token.startswith(b"/*") and token.endswith(b"*/")
                      and b"/*" not in token[2:-2] and b"*/" not in token[2:-2])
        elif kind == "identifier":
            _need(_IDENTIFIER.fullmatch(token) and token.lower() not in _EXCLUDED,
                  "unsupported SQL identifier")
        elif query and kind == "literal":
            _need(re.fullmatch(rb"0|[1-9][0-9]{0,9}", token), "expected an unsigned decimal literal")
        elif query and kind in {"*", "=", "<", ">", "<=", ">="}:
            _need(token == kind.encode())
        elif word:
            _need(token.lower() == kind[8:].encode() or (kind == "keyword_int" and token.lower() == b"integer"))
        else:
            _need(kind in {".", ",", ";", "(", ")"} and token == kind.encode())
    _need(not raw[end:].strip(_SPACE))


def _reference(node):
    parts = node.children
    _need(node.type == "object_reference" and _kinds(parts) in {
        ("identifier",), ("identifier", ".", "identifier")
    }, "expected a simple table reference")
    schema = parts[0].text.lower() if len(parts) == 3 else None
    return (schema, parts[-1].text.lower()), parts[-1]


def _items(parts, kind, limit):
    _need(len(parts) >= 3 and parts[0].type == "(" and parts[-1].type == ")")
    values = parts[1:-1]
    _need(len(values) % 2 and all(n.type == ("," if i % 2 else kind) for i, n in enumerate(values)))
    _need(len(values[::2]) <= limit, _LIMIT)
    return values[::2]


def _keys(node, columns, *, index):
    _need(node.type == ("index_fields" if index else "ordered_columns"))
    seen = set()
    for item in _items(node.children, "field" if index else "column", 16):
        parts = item.children
        if index and _kinds(parts) == ("identifier", "direction"):
            _need(_kinds(parts[-1].children) in {("keyword_asc",), ("keyword_desc",)})
        else:
            _need(_kinds(parts) == ("identifier",), "unsupported index expression")
        key = parts[0].text.lower()
        _need(key in columns and key not in seen, "unknown or repeated column")
        seen.add(key)


def _columns(node):
    parts = node.children
    constraints = []
    if len(parts) >= 4 and parts[-2].type == "constraints":
        constraints = parts[-2].children
        _need(len(constraints) % 2 == 0 and all(c.type == ("constraint" if i % 2 else ",")
                                             for i, c in enumerate(constraints)))
        parts = parts[:-2] + parts[-1:]
    names, primary = set(), 0
    for column in _items(parts, "column_definition", 32):
        fields = column.children
        _need(len(fields) >= 2 and fields[0].type == "identifier")
        name = fields[0].text.lower()
        _need(name not in names, "repeated SQL column")
        names.add(name)
        datatype = fields[1]
        _need(datatype.type == "keyword_text" or
              (datatype.type in {"bigint", "int", "smallint"}
               and _kinds(datatype.children) == ("keyword_" + datatype.type,)), "unsupported SQL type")
        flags = _kinds(fields[2:])
        if flags[:2] == ("keyword_not", "keyword_null"):
            flags = flags[2:]
        _need(flags in {(), ("keyword_unique",), ("keyword_primary", "keyword_key")})
        primary += "keyword_primary" in flags
    # Only simple table constraints. They do not count as explicit indexes.
    for item in constraints[1::2]:
        fields = item.children
        _need(_kinds(fields) in {("keyword_primary", "keyword_key", "ordered_columns"),
                                 ("keyword_unique", "ordered_columns")})
        _keys(fields[-1], names, index=False)
        primary += fields[0].type == "keyword_primary"
    _need(primary <= 1, "multiple primary keys")
    return names


def _statements(root):
    count, separated = 0, True
    for item in root.children:
        if item.type in _COMMENTS:
            continue
        if item.type == ";":
            _need(not separated)
            separated = True
            continue
        _need(separated and item.type == "statement" and item.child_count == 1)
        separated = False
        count += 1
        _need(count <= 64, _LIMIT)
        yield count, item.child(0)


def _declarations(file, root, selected):
    # Names of tables and named indexes occupy the same schema-local namespace.
    tables, names, modes, evidence = {}, set(), set(), []
    chosen = None
    for order, item in _statements(root):
        parts = item.children
        if item.type == "create_table":
            _need(_kinds(parts) == ("keyword_create", "keyword_table", "object_reference", "column_definitions"))
            key, name = _reference(parts[2])
            declared = key
            tables[key] = _columns(parts[3])
            if name == selected:
                chosen = key
                evidence.append(dict(file=file, role="table", statement=order, **position(name)))
        else:
            _need(item.type == "create_index", "expected only table and index declarations")
            unique = len(parts) > 1 and parts[1].type == "keyword_unique"
            head = ("keyword_create", "keyword_unique") if unique else ("keyword_create",)
            _need(_kinds(parts) == head + ("keyword_index", "identifier", "keyword_on",
                                          "object_reference", "index_fields"))
            key, target = _reference(parts[-2])
            _need(key in tables, "index lacks an earlier unambiguous table")
            _keys(parts[-1], tables[key], index=True)
            name = parts[-4]
            declared = key[0], name.text.lower()
            if key == chosen:
                evidence.append(dict(file=file, role="index", statement=order, unique=unique,
                                     target=dict(file=file, **position(target)), **position(name)))
        modes.add(key[0] is not None)
        _need(len(modes) == 1, "mixed SQL schema qualification")
        _need(declared not in names, "duplicate SQL relation declaration")
        names.add(declared)
    _need(chosen is not None, "select the table name in CREATE TABLE")
    return evidence, "explicit schema names" if chosen[0] is not None else "one lexical namespace"


def _comparison(contract, file, node, count):
    _need(type(contract) is IndexContract and type(contract.file) is str and contract.file == file
          and isinstance(contract.table, Node) and contract.table == node, "index contract target mismatch")
    values = contract.rows, contract.large_at, contract.max_explicit
    _need(all(type(v) is int and 0 <= v < 2**53 for v in values) and contract.large_at > 0,
          "invalid index contract")
    if contract.rows < contract.large_at:
        return "below-size"
    return "over-limit" if count > contract.max_explicit else "within-limit"


def describe(flow, file: str, node: Node, unit, *, contract: IndexContract | None = None) -> dict:
    """Count explicit declarations at one table name in this exact SQL tree."""
    try:
        _need(type(file) is str and len(file) <= 512 and isinstance(node, Node)
              and node.type == "identifier", "select the table name in CREATE TABLE")
        root = flow.ev.root_of(file)
        _need(root and root.type == "program" and not root.has_error and getattr(unit, "node", None) == root
              and unit.lang == flow.ev.language_of(file) == "sql", "expected a parsed SQL snapshot")
        raw = flow.ev._data[file]
        _need(len(raw) <= 16384 and root.descendant_count <= 4096, _LIMIT)
        _need(flow.ev.exact_node(file, *node.byte_range) == node, "SQL selection outside snapshot")
        _need(b"\0" not in raw)
        _tokens(root, raw)
        evidence, naming = _declarations(file, root, node)
        count = len(evidence) - 1
        result = dict(complete=True, kind="explicit-index-declarations", count=count, reasons=[],
                      assumptions=["PostgreSQL 18 identifiers", naming], evidence=evidence,
                      byteOffset=position(node)["byteOffset"])
        if contract is not None:
            result["comparison"] = _comparison(contract, file, node, count)
        return result
    except _Unknown as exc:
        return dict(complete=False, reasons=[str(exc)], assumptions=[], kind="unknown", evidence=[])
