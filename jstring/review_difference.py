"""One observable difference, never an attribution of cause or a review decision."""
from __future__ import annotations

from .git_snapshot import validate_path
from .inspection import FACTS
from .line_map import LineMap
from .model import MAX_VALUES
from .proof import MAX_STEPS

_MAX_NODES = 2048
_MAX_DEPTH = 32
_MAX_EXTRA_MAPS = 16
_NAMES = frozenset(FACTS)
# Only top-level answer fields qualify. A nested "value" may be an operand.
_RESULTS = ("value", "kind", "comparison", "status", "reachable", "mayReach",
            "nullness", "verdict", "interval")
_EDGE = {
    "calleeByteOffset": ("calleeFile", "callee"),
    "parameterByteOffset": ("calleeFile", "parameter"),
    "callByteOffset": ("callerFile", "caller"),
    "argumentByteOffset": ("callerFile", "argument"),
}


class _Limit(Exception):
    pass


def _position(sources, file, start, end):
    if (type(file) is not str or len(file) > 1024 or file not in sources
            or type(start) is not int or type(end) is not int
            or not 0 <= start < end <= len(sources[file])):
        return None
    try:
        validate_path(file)
    except ValueError:
        return None
    return {"file": file, "byteOffset": {"start": start, "end": end}}


def _location(sources, row, owner, key):
    span = row.get(key)
    if isinstance(span, dict):
        return _position(sources, row.get(owner), span.get("start"), span.get("end"))
    return None


class _Comparison:
    def __init__(self, a, b, maps):
        self.maps = maps
        self.remaining = _MAX_NODES
        self.name = None
        self.selection = ("selection", _position(maps.before, a.file, *a.span),
                          _position(maps.after, b.file, *b.span))

    def report(self, kind, where=None):
        role, old, new = where or self.selection
        if not old or not new:
            role, old, new = self.selection
        data = {"kind": kind, "role": role}
        if self.name in _NAMES:
            data["fact"] = self.name
        if old and new:
            data.update(before=old, after=new)
        return data

    def position(self, where):
        role, old, new = where
        if not old or not new:
            return self.report("unmapped")
        file = new["file"]
        if file != old["file"]:
            return self.report("evidence", where)
        maps = self.maps
        index = maps.cache.get(file)
        if index is None:
            # Classification can short-circuit before visiting this evidence.
            # Share extra indexes per review without altering mappingLimited.
            if not hasattr(maps, "_difference_cache"):
                maps._difference_cache = {}
            extra = maps._difference_cache
            if file not in extra:
                if len(extra) >= _MAX_EXTRA_MAPS:
                    raise _Limit
                extra[file] = LineMap(maps.before[file], maps.after[file])
            index = extra[file]
        span = new["byteOffset"]
        previous = index.map_new(span["start"], span["end"])
        if previous is None:
            return self.report("unmapped", where)
        span = old["byteOffset"]
        if previous != (span["start"], span["end"]):
            return self.report("evidence", where)
        return None

    def strings(self, a, b):
        if max(len(a.values), len(b.values)) > MAX_VALUES:
            raise _Limit
        changed = a.kind != b.kind or set(a.values) != set(b.values)
        old = a._proof.steps if a._proof else ()
        new = b._proof.steps if b._proof else ()
        if max(len(old), len(new)) > MAX_STEPS:
            raise _Limit
        for x, y in zip(old, new):
            where = ("proof", _position(self.maps.before, x.file, x.start, x.end),
                     _position(self.maps.after, y.file, y.start, y.end))
            if (x.op, x.kind, x.file, x.input_kinds) != (y.op, y.kind, y.file, y.input_kinds):
                return self.report("result" if changed else "evidence", where)
            if y.file:
                delta = self.position(where)
                if delta:
                    return self.report("result", where) if changed else delta
        if changed or len(old) != len(new):
            return self.report("result" if changed else "evidence")
        return None

    def walk(self, a, b, depth=0, where=None, literal=False, result=False, reserved=False):
        if not reserved:
            self.remaining -= 1
        if depth > _MAX_DEPTH or self.remaining < 0:
            raise _Limit
        kind = "result" if result else "evidence"
        if type(a) is not type(b):
            return self.report(kind, where)
        if isinstance(b, (list, tuple)):
            if len(a) != len(b):
                return self.report(kind, where)
            for x, y in zip(a, b):
                delta = self.walk(x, y, depth + 1, where, literal, result)
                if delta:
                    return delta
            return None
        if not isinstance(b, dict):
            return None if a == b else self.report(kind, where)
        if max(len(a), len(b)) > self.remaining:
            raise _Limit
        # Charge every key before comparing key sets, even when nested
        # dictionaries share storage or a positional field will be skipped.
        self.remaining -= len(b)
        if a.keys() != b.keys():
            return self.report(kind, where)
        skip = ()
        if not literal:
            edge = (b.get("kind") == "parameter-argument"
                    and "callerFile" in b and "calleeFile" in b)
            skip = _EDGE if edge else ("line", "byteOffset")
            if edge or ("file" in b and "byteOffset" in b):
                fields = _EDGE if edge else {"byteOffset": ("file", "evidence")}
                for key, (owner, role) in fields.items():
                    pair = (role, _location(self.maps.before, a, owner, key),
                            _location(self.maps.after, b, owner, key))
                    delta = self.position(pair)
                    if delta:
                        return delta
                    if not edge:
                        where = pair
        # Literal containers are opaque data, including keys such as file,
        # byteOffset, line and parameter-argument endpoint fields.
        for key in b:
            if key in skip or (depth == 0 and key in _RESULTS and a.get("complete") and b.get("complete")):
                continue
            delta = self.walk(a[key], b[key], depth + 1, where, literal or key == "value",
                              result or (depth == 0 and key in _RESULTS), reserved=True)
            if delta:
                return delta
        return None

    def facts(self, a, b):
        if max(len(a), len(b)) > _MAX_NODES:
            raise _Limit
        if a.keys() != b.keys():
            return self.report("evidence")
        for name in a:
            self.name = name
            old, new = a[name], b[name]
            # A value change is often accompanied by a changed definition.
            # Prefer the result independently of the key insertion order.
            if isinstance(old, dict) and isinstance(new, dict) and old.get("complete") and new.get("complete"):
                for key in _RESULTS:
                    if (key in old) != (key in new):
                        return self.report("result")
                    if key in old:
                        found = self.walk(old[key], new[key], depth=1, literal=key == "value", result=True)
                        if found:
                            return found
            delta = self.walk(old, new)
            if delta:
                return delta
        return None


def difference(a, b, maps):
    """Return one bounded observation for a paired item, or None if none found."""
    comparison = _Comparison(a, b, maps)
    try:
        if a.facts is not None and b.facts is not None:
            return comparison.facts(a.facts, b.facts)
        if a.value is not None and b.value is not None:
            return comparison.strings(a.value, b.value)
    except _Limit:
        return comparison.report("limit")
    return None


def brief(observation):
    """Rebuild the allowed fields for model context. Never forward arbitrary keys."""
    if type(observation) is not dict:
        raise ValueError("invalid difference")
    kind, role = observation.get("kind"), observation.get("role")
    if (type(kind) is not str or kind not in {"result", "evidence", "unmapped", "limit"} or
            type(role) is not str or role not in {"selection", "proof", "evidence", "caller",
                                                  "argument", "callee", "parameter"}):
        raise ValueError("invalid difference category")
    result = dict(kind=kind, role=role)
    if "fact" in observation:
        name = observation["fact"]
        if type(name) is not str or name not in _NAMES:
            raise ValueError("invalid difference fact")
        result["fact"] = name
    if "before" in observation or "after" in observation:
        for key in ("before", "after"):
            ref = observation.get(key)
            if type(ref) is not dict or type(ref.get("byteOffset")) is not dict:
                raise ValueError("invalid difference position")
            span, file = ref["byteOffset"], ref.get("file")
            left, right = span.get("start"), span.get("end")
            if (type(file) is not str or len(file) > 1024 or type(left) is not int or
                    type(right) is not int or not 0 <= left < right):
                raise ValueError("invalid difference position")
            result[key] = dict(file=validate_path(file), byteOffset=dict(start=left, end=right))
    return result
