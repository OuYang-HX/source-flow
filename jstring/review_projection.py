"""Private row alignment of already projected finite observations in one review."""

from math import prod


_MODELS = {"text", "length", "symbol", "structure", "sql-text", "sql-length", "sql-structure"}
_COUNTS = ("same", "changed", "added", "removed", "excluded")
_MAX_READS = 4096
_MAX_ROWS = 8_388_608
_MAX_DISTINCT = 4096
_MAX_CHARS = 1 << 20
_MAX_MASKS = 65_536
_MAX_BITS = 1 << 26
_LIMIT = "projection alignment work limit exceeded"


def _unknown(reason, status="unsupported"):
    return dict(complete=False, status=status, comparison="unknown", reasons=[reason])


def _identity_size(identity, width):
    """Count private names, including an optional (qualified path, alias flag)."""
    if type(identity) is not tuple or len(identity) != 2:
        return None
    relation, names = identity
    if type(names) is not tuple or len(names) != width:
        return None
    if type(relation) is tuple and len(relation) == 2 and type(relation[1]) is bool:
        relation = relation[0]
    path = relation if type(relation) is tuple else (relation,)
    if not 1 <= len(path) <= 2:
        return None
    tokens = path + names
    if any(type(n) not in (bytes, str) or not n or len(n) > 256 for n in tokens):
        return None
    if len(set(names)) != width:
        return None
    return sum(map(len, tokens))


class Alignment:
    def __init__(self, mode, selected, contract):
        model = contract.get("model") if isinstance(contract, dict) else None
        if (mode != "paired" or selected != ("input_influence",)
                or type(model) is not str or model not in _MODELS):
            raise ValueError("projection alignment requires paired finite text observations")
        self.order = "column" if model.startswith("sql-") else "position"
        self._model = model
        self._ids = {}
        self._sources = {}
        self._results = {}
        self._rows = self._chars = self._masks = self._bits = 0
        self._finished = False

    def _domain(self, fact):
        axes = fact.get("radices")
        size = fact.get("rows")
        expected = "columns" if self.order == "column" else "parameters"
        if (fact.get("model", self._model) != self._model or fact.get("inputOrder", expected) != expected
                or type(axes) not in (list, tuple) or not 1 <= len(axes) <= 16
                or any(type(r) is not int or r not in (2, 3) for r in axes)
                or type(size) is not int or not 1 <= size <= 65536 or prod(axes) != size):
            return None
        return tuple(axes)

    def record(self, fact, values, identity=None):
        """Keep row masks with temporary shared numbers, never attach them to the fact."""
        if (self._finished or fact.get("complete") is not True or id(fact) in self._results
                or len(self._results) >= _MAX_READS):
            return
        axes = self._domain(fact)
        if axes is None or type(values) is not dict:
            return
        size = fact["rows"]
        groups = len(values)
        cost = size * groups
        if (self._rows + size > _MAX_ROWS or self._masks + groups > _MAX_MASKS
                or self._bits + cost > _MAX_BITS or groups > _MAX_DISTINCT):
            return
        chars = 0
        if self.order == "column":
            chars = _identity_size(identity, len(axes))
            if chars is None:
                self._results[id(fact)] = (fact, None)
                return
            if identity in self._sources:
                chars = 0
        elif identity is not None:
            self._results[id(fact)] = (fact, None)
            return

        reached = 0
        fresh = []
        kind = type(next(iter(values), None))
        for value, mask in values.items():
            if (kind not in (str, int, bool) or type(value) is not kind
                    or type(mask) is not int or mask <= 0 or mask.bit_length() > size or reached & mask):
                self._results[id(fact)] = (fact, None)
                return
            if kind is int and value.bit_length() > 64:
                return
            reached |= mask
            key = (kind, value)
            if key not in self._ids:
                fresh.append(key)
                if kind is str:
                    chars += len(value)
        if reached.bit_count() != fact.get("reached", reached.bit_count()):
            self._results[id(fact)] = (fact, None)
            return
        if self._chars + chars > _MAX_CHARS or len(self._ids) + len(fresh) > _MAX_DISTINCT:
            return

        self._rows += size
        self._chars += chars
        self._masks += groups
        self._bits += cost
        for key in fresh:
            self._ids[key] = len(self._ids)
        source = self._sources.setdefault(identity, len(self._sources))
        masks = {self._ids[kind, value]: mask for value, mask in values.items()}
        # Keep the fact alive for its identity. It contains no private value table.
        self._results[id(fact)] = (fact, (axes, source, reached, masks))

    def finish(self):
        self._ids.clear()
        self._sources.clear()
        self._finished = True

    def compare(self, old, new, errors):
        if old is None or new is None or errors or old.language != new.language:
            return _unknown("requires a unique pair in complete snapshots of the same language")
        a, b = old.facts["input_influence"], new.facts["input_influence"]
        if a.get("complete") is not True or b.get("complete") is not True:
            limited = "exhausted" in (a.get("status"), b.get("status"))
            return _unknown("incomplete observation", "exhausted" if limited else "unsupported")
        axes = self._domain(a)
        if axes is None or axes != self._domain(b):
            return _unknown("different observation domains")
        if id(a) not in self._results or id(b) not in self._results:
            return _unknown(_LIMIT, "exhausted")
        left, right = self._results[id(a)][1], self._results[id(b)][1]
        if left is None or right is None or left[:2] != right[:2] or left[0] != axes:
            return _unknown("incompatible observation sources or domains")
        prior, before = left[2:]
        current, after = right[2:]
        same = sum((mask & after.get(key, 0)).bit_count() for key, mask in before.items())
        changed = (prior & current).bit_count() - same
        added = (current & ~prior).bit_count()
        removed = (prior & ~current).bit_count()
        excluded = a["rows"] - (prior | current).bit_count()
        outcome = "changed" if changed or added or removed else "equal"
        return dict(complete=True, status="solved", comparison=outcome, rows=a["rows"],
                    same=same, changed=changed, added=added, removed=removed, excluded=excluded)


def brief(delta):
    """Only validated categories and integer counts can reach the review summary."""
    unknown = dict(comparison="unknown")
    if (type(delta) is not dict or delta.get("complete") is not True
            or type(delta.get("status")) is not str or delta["status"] != "solved"):
        return unknown
    size = delta.get("rows")
    counts = {key: delta.get(key) for key in _COUNTS}
    if (type(size) is not int or not 1 <= size <= 65536
            or not all(type(v) is int and 0 <= v <= size for v in counts.values())
            or sum(counts.values()) != size):
        return unknown
    outcome = "changed" if counts["changed"] or counts["added"] or counts["removed"] else "equal"
    if type(delta.get("comparison")) is not str or delta["comparison"] != outcome:
        return unknown
    return dict(comparison=outcome, rows=size, **counts)
