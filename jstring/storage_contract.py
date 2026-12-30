"""Closed Inspector contract for SQLite storage facts."""
from . import storage_values
from .decision_errors import InvalidInput
from .contracts import _array, _require, _shape

_CLASSES = ("NULL", "INTEGER", "REAL", "TEXT", "BLOB")


def bind(obj):
    try:
        return _bind(obj)
    except storage_values._Rejected as exc:
        raise InvalidInput(str(exc)) from exc


def _bind(obj):
    fields = ("table", "columns", "write")
    _require(len(obj) <= 4 and all(type(k) is str for k in obj))
    if "expected" in obj:
        _shape(obj, *fields, "expected")
    else:
        _shape(obj, *fields)
    _require(type(obj["write"]) is str)
    table, columns = storage_values._contract({k: obj[k] for k in fields})
    write = dict(table=table, columns=columns, write=obj["write"])
    if "expected" not in obj:
        return write, None

    entries = obj["expected"]
    _require(type(entries) is dict and len(entries) == len(columns))
    expected = {}
    for name, values in entries.items():
        key = storage_values._key(name)
        _require(key in columns and key not in expected, "expected one requirement per column")
        _require(_array(values, len(_CLASSES)) and
                 all(type(v) is str and v in _CLASSES for v in values)
                 and len(set(values)) == len(values), "expected distinct storage classes")
        expected[key] = tuple(values)
    return write, expected


def describe(flow, file, node, unit, *, contract):
    write, expected = contract
    report = storage_values.describe(file, node, unit.lang, write)
    if expected is not None:
        report["comparison"] = "unknown"
        if report["complete"]:
            allowed = expected[report["column"]]
            report["comparison"] = "within" if report["storageClass"] in allowed else "outside"
    return report
