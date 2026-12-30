"""Conditional SQLite storage classes for one explicitly contracted INSERT."""
import re

from .decision_errors import Unsupported, is_strict
from .structure import position

_AFFINITIES = ("INTEGER", "NUMERIC", "REAL", "TEXT", "BLOB")
_NAME = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]{0,62}")
_NUMBER = re.compile(r"-?[0-9]{1,19}")
_SPACE = b" \n\r\t\f"


class _Rejected(ValueError):
    pass


def _need(ok, reason="unsupported INSERT syntax"):
    if not ok:
        raise (_Rejected if is_strict() else ValueError)(reason)


def _key(raw):
    _need(type(raw) is str and _NAME.fullmatch(raw), "unsupported identifier")
    return raw.lower()


def _contract(data):
    _need(type(data) is dict and len(data) == 3 and
          data.get("write") == "sqlite-ordinary-insert", "expected ordinary write contract")
    columns = data.get("columns")
    _need(type(columns) is dict and 1 <= len(columns) <= 32, "expected column affinities")
    result = {}
    for name, affinity in columns.items():
        key = _key(name)
        _need(key not in result and type(affinity) is str and affinity in _AFFINITIES,
              "ambiguous column or unknown affinity")
        result[key] = affinity
    return _key(data.get("table")), result


def _items(group, kind):
    parts = group.children
    _need(3 <= len(parts) <= 65 and len(parts) % 2 == 1)
    _need(parts[0].type == "(" and parts[-1].type == ")")
    _need(all(c.type == "," for c in parts[2:-1:2]))
    items = parts[1:-1:2]
    _need(all(c.type == kind for c in items))
    return items


def _classes(token, affinity):
    value = token.text.decode()
    _need(len(value) <= 256, "literal budget exceeded")
    if value.upper() == "NULL" and value.isascii():
        return "NULL", "NULL"
    if re.fullmatch(r"'(?:[^'\x00\\]|'')*'", value):
        initial = "TEXT"
        value = value[1:-1].replace("''", "'")
        if affinity in ("BLOB", "TEXT") or re.fullmatch("[A-Za-z]+", value):
            return initial, "TEXT"
    else:
        initial = "INTEGER"
    _need(_NUMBER.fullmatch(value) and -(1 << 63) < int(value) < (1 << 63),
          "unsupported numeric conversion")
    return initial, affinity if affinity in ("TEXT", "REAL") else "INTEGER"


def _mapping(node):
    values = node.parent
    _need(values and values.type == "list" and node.type == "literal")
    insert = values.parent
    _need(insert and insert.type == "insert")
    stmt = insert.parent
    _need(stmt and stmt.type == "statement" and stmt.child_count == 1)
    root = stmt.parent
    _need(root and root.type == "program" and not root.parent and not root.has_error)
    _need(root.end_byte <= 8192, "statement budget exceeded")
    _need([c.type for c in root.children] in (["statement"], ["statement", ";"]))
    _need([c.type for c in insert.children] == [
        "keyword_insert", "keyword_into", "object_reference", "list", "keyword_values", "list"])
    _, _, table, names, _, last = insert.children
    _need(last == values and table.child_count == 1 and table.child(0).type == "identifier")
    columns = _items(names, "column")
    tokens = _items(values, "literal")
    _need(len(columns) == len(tokens))
    # Reject extras, embedded comments and non-SQLite whitespace between tokens.
    for parent in (root, stmt, insert, names, values):
        end = parent.start_byte
        for part in parent.children:
            _need(not part.is_extra and not root.text[end-root.start_byte:
                                                     part.start_byte-root.start_byte].strip(_SPACE))
            end = part.end_byte
    keys = [_key(c.text.decode()) for c in columns]
    _need(len(set(keys)) == len(keys), "duplicate column")
    return table, keys, columns, tokens


def describe(file, node, lang, contract=None):
    """Select the entire literal. Only the teacher supplies table and affinities."""
    report = dict(kind="storage-values", complete=False, reasons=[], evidence=[])
    try:
        _need(lang == "sql" and node is not None, "expected SQL literal")
        name, affinities = _contract(contract)
        # exact_node can select a keyword nested at the same byte range.
        parent = node.parent
        if (parent and parent.type == "literal" and parent.start_byte == node.start_byte
                and parent.end_byte == node.end_byte):
            node = parent
        table, keys, columns, tokens = _mapping(node)
        _need(_key(table.text.decode()) == name and set(keys) == affinities.keys(),
              "write differs from contract")
        classes = [_classes(token, affinities[key]) for key, token in zip(keys, tokens)]
        index = tokens.index(node)
        key = keys[index]
        initial, stored = classes[index]
        evidence = [dict(file=file, role=role, **position(site)) for role, site in (
            ("sql-table", table), ("sql-column", columns[index]), ("sql-value", node))]
        report.update(complete=True, table=name, column=key, ordinal=index + 1,
                      affinity=affinities[key], inputClass=initial, storageClass=stored,
                      evidence=evidence, assumptions=["sqlite-ordinary-insert", "successful write"])
    except ValueError as exc:
        if is_strict():
            if isinstance(exc, _Rejected):
                raise Unsupported(str(exc)) from exc
            raise
        report["reasons"].append(str(exc))
    return report
