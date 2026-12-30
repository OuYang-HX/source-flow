"""Exact, private alignment of two finite text results in one paired review.

Equal partitions in two versions need not stand for the same strings. Give
equal strings the same temporary integer during analysis, then release the
string table before pairing. No value, digest or identifier is exported.
"""
from .text_choices import _row_ids

_OPTIONS = {"boundary": "function", "choices": "composed-text"}
_MAX_DISTINCT = 4096
_MAX_CHARS = 1 << 20
_MAX_GROUPS = 65_536
_MAX_READS = 4096
_CLASSES = ("same", "changed", "added", "removed", "excluded")


def _unknown(reason, status="unsupported"):
    return dict(complete=False, status=status, comparison="unknown", reasons=[reason])


class Alignment:
    def __init__(self, mode, selected, contract):
        if mode != "paired" or selected != ("argument_sources",) or contract != _OPTIONS:
            raise ValueError("text alignment requires paired records and the composed-text argument_sources contract")
        self._ids = {}
        self._results = {}
        self._chars = self._groups = 0

    def record(self, fact, values):
        """Store only completed answers, after the solver has checked the whole domain."""
        if len(self._results) >= _MAX_READS or self._groups + len(values) > _MAX_GROUPS:
            return
        fresh = [v for v in values if v not in self._ids]
        cost = sum(map(len, fresh))
        if self._chars + cost > _MAX_CHARS or len(self._ids) + len(fresh) > _MAX_DISTINCT:
            return
        for v in fresh:
            self._ids[v] = len(self._ids)
        self._chars += cost
        self._groups += len(values)
        masks = {self._ids[v]: bits for v, bits in values.items()}
        # The instance is retained while its id is used as a key. A repeated
        # selection on one side can borrow the same read without consuming it.
        self._results[id(fact)] = (fact, masks)

    def finish(self):
        self._ids.clear()

    def compare(self, old, new, source_errors):
        if old is None or new is None:
            return _unknown("no unique pair")
        if source_errors or old.language != new.language:
            return _unknown("requires complete snapshots in the same language")
        a, b = old.facts["argument_sources"], new.facts["argument_sources"]
        if not a["complete"] or not b["complete"]:
            limited = "exhausted" in (a.get("status"), b.get("status"))
            return _unknown("one or both text reads are incomplete", "exhausted" if limited else "unsupported")
        if a["inputs"] != b["inputs"]:
            return _unknown("different Boolean parameter counts")
        if id(a) not in self._results or id(b) not in self._results:
            return _unknown("text alignment work limit exceeded", "exhausted")
        count = a["inputs"]
        universe = (1 << count) - 1
        left, right = self._results[id(a)][1], self._results[id(b)][1]
        # Rows have already been proved disjoint within each answer.
        prior, current = sum(left.values()), sum(right.values())
        same = sum(bits & right.get(key, 0) for key, bits in left.items())
        changed = (prior & current) ^ same
        added, removed = current & ~prior, prior & ~current
        excluded = universe ^ (prior | current)
        outcome = "changed" if changed | added | removed else "equal"
        masks = same, changed, added, removed, excluded
        return dict(complete=True, status="solved", inputs=count, comparison=outcome,
                    **{key: list(_row_ids(bits)) for key, bits in zip(_CLASSES, masks, strict=True)})


def brief(value):
    """Only publish a small allowlist of trusted categories and bounded counts."""
    fallback = dict(comparison="unknown")
    if type(value) is not dict or value.get("complete") is not True:
        return fallback
    category, size = value.get("comparison"), value.get("inputs")
    if (type(category) is not str or category not in {"equal", "changed"}
            or type(size) is not int or size < 1 or size > 256 or size & (size-1)):
        return fallback
    groups = [value.get(k) for k in _CLASSES]
    if not all(type(group) is list and len(group) <= size for group in groups):
        return fallback
    counts = {k: len(group) for k, group in zip(_CLASSES, groups, strict=True)}
    if sum(counts.values()) != size:
        return fallback
    return dict(comparison=category, inputs=size, **counts)
