"""Bind one standalone PostgreSQL 18 GROUP BY or ORDER BY reference.

The proof concerns a position in the local SELECT list. It assumes ordinary
PostgreSQL syntax and makes no assertion about types, execution or validity
of the rest of the query. No database catalog is available.
"""
from __future__ import annotations

import re

from tree_sitter import Node

from .decision_errors import Exhausted, Unsupported, is_strict
from .sql_indexes import _EXCLUDED
from .structure import position


_WORD = re.compile(rb"[a-zA-Z_][a-zA-Z_0-9$]{0,62}")
_QUOTED = re.compile(rb'"(?:[^"\0]|"")+"')
_NUMBER = re.compile(rb"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")
_STRING = re.compile(rb"'(?:[^'\\]|'')*'")
_LIMIT = "SQL projection budget exceeded"
_SITE = "expected a standalone GROUP BY or ORDER BY name or position"
_INPUT = "cannot exclude a matching input column in GROUP BY"


class _Unknown(Exception):
    pass


class _Budget(_Unknown):
    pass


def _budget(ok, reason):
    if not ok:
        raise _Budget(reason)


def _need(ok, reason="unsupported PostgreSQL projection syntax"):
    if not ok:
        raise _Unknown(reason)


def _parts(node):
    return tuple(n for n in node.children if not n.is_extra)


def _kinds(nodes):
    return tuple(n.type for n in nodes)


def _items(parts, kind=None):
    _budget(len(parts) <= 255, _LIMIT)
    _need(len(parts) % 2 and all(n.type == "," for n in parts[1::2]))
    if kind is not None:
        _need(all(n.type == kind for n in parts[::2]))
    return parts[::2]


def _name(node):
    # The multi-dialect grammar can label a double-quoted name as a literal.
    # PostgreSQL uses double quotes for identifiers, never string constants.
    token = node.text
    if token.startswith(b'"'):
        _need(len(token) <= 128 and _QUOTED.fullmatch(token), "invalid delimited identifier")
        result = token[1:-1].replace(b'""', b'"')
        _need(len(result) <= 63, "identifier may be truncated")
        return result
    _need(node.type == "identifier" and _WORD.fullmatch(token) and token.lower() not in _EXCLUDED,
          "unsupported or ambiguous SQL name")
    return token.lower()


_CAST_SPELLINGS = {"int": (b"integer", b"int4"), "bigint": (b"int8",), "smallint": (b"int2",),
                   "char": (b"character",)}


def _tokens(root, data, *, scoped=False, cast_aliases=False):
    """Guard against cross-dialect tokenization and omitted source bytes."""
    pending = [(root, 0)]
    end, word = root.start_byte if scoped else 0, False
    while pending:
        node, level = pending.pop()
        _budget(level <= 64, _LIMIT)
        _need(not node.is_missing)
        if node.child_count:
            pending.extend((child, level + 1) for child in reversed(node.children))
            continue
        start = node.start_byte
        _need(end <= start < node.end_byte and not data[end:start].strip(b" \t\r\n\f"))
        token, kind = data[start:node.end_byte], node.type
        keyword = kind.startswith("keyword_")
        current = keyword or kind in {"identifier", "literal", "parameter"}
        _need(not (word and current and end == start), "ambiguous SQL token boundary")
        end, word = node.end_byte, current
        if kind == "comment":
            # The grammar includes CR in a -- token when the line ends in
            # CRLF. Embedded CR must still be rejected, as it ends the line.
            if data[end:end+1] == b"\n":
                token = token.removesuffix(b"\r")
            _need(token.startswith(b"--") and b"\r" not in token and b"\n" not in token
                  and (end == len(data) or data[end:end + 1] in (b"\r", b"\n")))
        elif kind == "marginalia":
            _need(token.startswith(b"/*") and token.endswith(b"*/")
                  and b"/*" not in token[2:-2] and b"*/" not in token[2:-2])
        elif keyword:
            expected = kind[8:]
            if token.lower() != expected.encode():
                # A few PostgreSQL aliases are tokenized as their shorter spelling.
                _need(cast_aliases and token.lower() in _CAST_SPELLINGS.get(expected, ())
                      and node.parent and node.parent.type == expected and node.parent.parent
                      and node.parent.parent.type == "cast", "unsupported SQL keyword spelling")
        else:
            _need(not node.is_extra)
    _need(not data[end:root.end_byte if scoped else None].strip(b" \t\r\n\f"))


def _target(node):
    _need(node.type in {"identifier", "literal"} and node.parent is not None, _SITE)
    value = node
    if node.type == "identifier":
        value = node.parent
        _need(value.type == "field" and _parts(value) == (node,), _SITE)
    parent = value.parent
    _need(parent is not None, _SITE)
    if parent.type == "order_target":
        parts = _parts(parent)
        _need(parts and parts[0] == value, _SITE)
        mods = parts[1:]
        if mods and mods[0].type == "direction":
            _need(_kinds(_parts(mods[0])) in {("keyword_asc",), ("keyword_desc",)})
            mods = mods[1:]
        _need(_kinds(mods) in {(), ("keyword_nulls", "keyword_first"), ("keyword_nulls", "keyword_last")})
        clause, item, kind = parent.parent, parent, "order"
    else:
        clause, item, kind = parent, value, "group"
    _need(clause is not None and clause.type == kind + "_by" and clause.parent.type == "from", _SITE)
    parts = _parts(clause)
    _need(_kinds(parts[:2]) == ("keyword_" + kind, "keyword_by") and item in _items(parts[2:]), _SITE)
    if node.type == "literal" and node.text.isdigit():
        significant = node.text.lstrip(b"0")
        _need(0 < len(significant) <= 3, "projection position out of range")
        return clause, kind, "ordinal", int(significant)
    return clause, kind, "alias", _name(node)


def _reference(node):
    parts = _parts(node)
    _need(node.type == "object_reference" and _kinds(parts) in {
        ("identifier",), ("identifier", ".", "identifier")})
    return tuple(_name(x) for x in parts[::2])


def _scalar(node):
    """Return an inherited field label. Leave generated expression names open."""
    parts = _parts(node)
    if node.type == "field":
        _need(_kinds(parts) in {("identifier",), ("object_reference", ".", "identifier")})
        if len(parts) > 1:
            _reference(parts[0])
        return _name(parts[-1])
    if node.type == "literal":
        token = node.text
        if token.startswith(b'"'):
            return _name(node)
        _need(_NUMBER.fullmatch(token) or _STRING.fullmatch(token)
              or token.lower() in {b"true", b"false", b"null"}, "unsupported literal")
        return None
    if node.type == "parenthesized_expression" and len(parts) == 3:
        _need(parts[0].type == "(" and parts[-1].type == ")")
        return _scalar(parts[1])
    if node.type == "binary_expression" and len(parts) == 3 and parts[1].type in {"+", "-", "*", "/", "%"}:
        _scalar(parts[0])
        _scalar(parts[2])
        return None
    raise _Unknown("unsupported expression or wildcard projection")


def _term(node):
    parts = _parts(node)
    _need(parts and parts[0] == node.child_by_field_name("value"))
    value = parts[0]
    alias = node.child_by_field_name("alias")
    if alias is not None:
        _need(parts[-1] == alias and _kinds(parts[1:]) in {("identifier",), ("keyword_as", "identifier")})
    else:
        _need(len(parts) == 1)
    if value.type == "invocation":
        # A star argument is distinct from a projection that expands columns.
        call = _parts(value)
        _need(_kinds(call) == ("object_reference", "(", "term", ")"))
        name = _reference(call[0])[-1]
        args = _parts(call[2])
        _need(len(args) == 1)
        if args[0].type == "all_fields":
            _need(args[0].text == b"*")
        else:
            _scalar(args[0])
    else:
        name = _scalar(value)
    return node, _name(alias) if alias is not None else name


def _query(scope):
    """Keep only the direct list of one SELECT, never a sibling or nested list."""
    _need(scope is not None and scope.type in {"statement", "subquery"}, "expected a simple SELECT block")
    parts = _parts(scope)
    if scope.type == "subquery":
        _need(parts[0].type == "(" and parts[-1].type == ")")
        parts = parts[1:-1]
    source = parts[-1] if parts and parts[-1].type == "from" else None
    if source is not None:
        parts = parts[:-1]
    _need(parts and parts[-1].type == "select", "expected one simple SELECT list")
    prefix, select = parts[:-1], _parts(parts[-1])
    ctes = ()
    if prefix:
        _need(prefix[0].type == "keyword_with")
        ctes = _items(prefix[1:], "cte")
    _need(_kinds(select) in {("keyword_select", "select_expression"),
                             ("keyword_select", "keyword_distinct", "select_expression"),
                             ("keyword_select", "keyword_all", "select_expression")})
    return tuple(_term(t) for t in _items(_parts(select[-1]), "term")), source, ctes


def _labels(scope):
    return tuple(name for _, name in _query(scope)[0])


def _rename(labels, names):
    _need(len(names) <= len(labels), "too many derived column names")
    return names + labels[len(names):]


def _with_names(ctes):
    result = {}
    for cte in ctes:
        parts = _parts(cte)
        _need(len(parts) >= 5 and _kinds(parts[-4:]) == ("keyword_as", "(", "statement", ")"))
        name = _name(parts[0])
        _need(name not in result, "duplicate common table expression")
        names = ()
        if len(parts) > 5:
            _need(parts[1].type == "(" and parts[-5].type == ")")
            names = tuple(_name(n) for n in _items(parts[2:-5], "identifier"))
        result[name] = _rename(_labels(parts[-2]), names)
    return result


def _list(node, kind):
    parts = _parts(node)
    _need(parts and parts[0].type == "(" and parts[-1].type == ")")
    return _items(parts[1:-1], kind)


def _values(node):
    parts = _parts(node)
    _need(parts and parts[0].type == "keyword_values")
    widths = set()
    for row in _items(parts[1:], "list"):
        values = _list(row, "literal")
        for value in values:
            _need(not value.text.startswith(b'"'))
            _scalar(value)
        widths.add(len(values))
    _need(len(widths) == 1, "inconsistent VALUES widths")
    return tuple(f"column{i + 1}".encode() for i in range(widths.pop()))


def _relation(node, common):
    parts = _parts(node)
    names = ()
    alias = node.child_by_field_name("alias")
    if parts and parts[-1].type == "list":
        _need(alias is not None)
        columns = _list(parts[-1], "column")
        _need(all(_kinds(_parts(c)) == ("identifier",) for c in columns))
        names = tuple(_name(_parts(c)[0]) for c in columns)
        parts = parts[:-1]
    if alias is not None:
        _need(parts and parts[-1] == alias)
        _name(alias)
        parts = parts[:-2] if len(parts) >= 2 and parts[-2].type == "keyword_as" else parts[:-1]
    kinds = _kinds(parts)
    if kinds == ("object_reference",):
        path = _reference(parts[0])
        labels = common.get(path[0]) if len(path) == 1 else None
    elif kinds == ("subquery",):
        labels = _labels(parts[0])
    elif kinds == ("(", "values", ")"):
        labels = _values(parts[1])
    else:
        raise _Unknown("unsupported or dynamic relation")
    # Even a list of renamed columns may cover only a prefix of a base
    # table. It cannot reveal the rest of an unknown catalog schema.
    return None if labels is None else _rename(labels, names)


def _sources(source, ctes, group_name):
    parts = _parts(source)
    _need(parts and parts[0].type == "keyword_from")
    common = _with_names(ctes)
    count = 0
    for child in parts[1:]:
        if child.type in {",", "where", "group_by", "having", "order_by", "limit", "offset"}:
            continue
        if child.type in {"join", "cross_join"}:
            relations = [n for n in _parts(child) if n.type == "relation"]
            _need(len(relations) == 1)
            child = relations[0]
        _need(child.type == "relation", "unsupported table expression")
        count += 1
        _budget(count <= 32, _LIMIT)
        labels = _relation(child, common)
        if group_name is not None:
            _need(labels is not None and None not in labels, _INPUT)
            _need(group_name not in labels, "GROUP BY resolves to an input column")
    _need(count)


def _bind(node, no_input=()):
    clause, kind, via, key = _target(node)
    terms, source, ctes = _query(clause.parent.parent)
    _need(source == clause.parent)
    if source in no_input:
        # No table name or column is inferred from the parser-only context.
        # Exclude correlated fields and generated labels that depend on a table.
        pending = [term.child_by_field_name("value") for term, _ in terms]
        while pending:
            value = pending.pop()
            _need(value.type not in {"field", "invocation", "all_fields"} and
                  not (value.type == "literal" and value.text.startswith(b'"')),
                  "table-dependent projection without a source")
            pending.extend(_parts(value))
    else:
        _sources(source, ctes, key if kind == "group" and via == "alias" else None)
    if via == "ordinal":
        _need(key <= len(terms), "projection position out of range")
        index = key
    else:
        _need(all(name is not None for _, name in terms), "unresolved generated column label")
        matches = [i for i, (_, name) in enumerate(terms, 1) if name == key]
        _need(len(matches) == 1, "missing or ambiguous output name")
        index = matches[0]
    term = terms[index - 1][0]
    if kind == "group":
        _need(term.child_by_field_name("value").type != "invocation", "unresolved grouping expression")
    return kind, via, index, term


def _answer(file, site, kind, via, index, term):
    return dict(kind="sql-projection", complete=True, reasons=[], **site, clause=kind, via=via,
                ordinal=index, projection=dict(file=file, **term),
                assumptions=["PostgreSQL 18 SELECT name resolution", "UTF-8, 63-byte identifier limit"])


def _unresolved(site, reason):
    return dict(kind="sql-projection", complete=False, reasons=[reason], **site, clause=None,
                via=None, ordinal=None, projection=None, assumptions=[])


def describe(flow, file, node, unit):
    """Describe an output binding at exactly the selected token, if unique."""
    site = position(node) if isinstance(node, Node) else dict(line=None, byteOffset=None)
    try:
        _need(isinstance(node, Node) and type(file) is str and len(file) <= 512, _SITE)
        ev = flow.ev
        root = ev.root_of(file)
        _need(root and root.type == "program" and not root.has_error and getattr(unit, "node", None) == root
              and unit.lang == ev.language_of(file) == "sql", "expected a parsed SQL snapshot")
        data = ev._data[file]
        _budget(len(data) <= 32768 and root.descendant_count <= 4096, _LIMIT)
        _need(ev.exact_node(file, *node.byte_range) == node, "SQL selection outside snapshot")
        _need(b"\0" not in data)
        _tokens(root, data)
        kind, via, index, term = _bind(node)
        return _answer(file, site, kind, via, index, position(term))
    except _Unknown as exc:
        if is_strict():
            raise (Exhausted if isinstance(exc, _Budget) else Unsupported)(str(exc)) from exc
        return _unresolved(site, str(exc))
