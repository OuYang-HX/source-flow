"""Compare two verified selections by position or bound SQL column identity."""
from __future__ import annotations

from .boolean_domain import _domain, _evaluate
from .boolean_pair import _comparison, _unknown
from .decision_errors import Reason

_MAX_READS = 4096
_MAX_ROWS = 8_388_608
_MAX_SQL_NODES = 65_536


def _columns(unit, declarations):
    # Called only after boolean_sql.extract validated the entire single-table
    # query. Ignore a table alias, but require the actual relation and site.
    from .sql_projection import _name, _parts, _reference
    statement = _parts(unit.node)[0]
    source = _parts(_parts(statement)[1])
    path = _reference(_parts(source[1])[0])
    return (path, len(source) == 3), tuple(_name(column) for column in declarations)


class Alignment:
    def __init__(self, mode, selected, contract):
        if (mode != "paired" or selected != ("boolean_outcomes",) or not contract
                or contract.get("inputs") not in ("parameters", "columns")):
            raise ValueError("Boolean alignment requires paired records with parameter or column inputs")
        self.order = "position" if contract["inputs"] == "parameters" else "column"
        self._tables = {}
        self._rows = self._nodes = 0

    def record(self, fact, axes, tree, declarations, unit):
        # Tables stay private to one pair of snapshots. A formula is needed
        # only for SQL, where the first use of two columns may trade places.
        count = unit.node.descendant_count if unit.lang == "sql" else 0
        if (len(self._tables) >= _MAX_READS or self._rows + axes[-1] > _MAX_ROWS
                or self._nodes + count > _MAX_SQL_NODES):
            return
        self._rows += axes[-1]
        self._nodes += count
        relation, names = _columns(unit, declarations) if count else (None, ())
        self._tables[id(fact)] = (fact, axes, relation, names, tree if count else None)

    def compare(self, old, new, errors, *, include_values):
        data = self._compare(old, new, errors)
        if not include_values:
            data.pop("first")
        return data

    def _compare(self, old, new, errors):
        if old is None or new is None or errors or old.language != new.language:
            return _unknown(Reason.UNSUPPORTED, "pair")
        rows = []
        for side, site in (("before", old), ("after", new)):
            fact = site.facts["boolean_outcomes"]
            if not fact["complete"]:
                return _unknown(Reason(fact.get("status", "indeterminate")), side)
            table = self._tables.get(id(fact))
            if table is None:
                return _unknown(Reason.EXHAUSTED, side)
            rows.append(table)
        (_, a, source, left, _), (_, b, target, right, formula) = rows
        radices, strides, original, size = a
        if radices != b[0] or source != target or set(left) != set(right):
            return _unknown(Reason.UNSUPPORTED, "pair")
        revised = b[2]
        if left != right:
            # Remap axes, never result rows. Infer-mode SQL uses a uniform
            # NULL policy, and every name in the formula is already bound.
            _, _, axes, full = _domain(tuple(n == 3 for n in radices))
            by_name = dict(zip(left, axes, strict=True))
            revised = _evaluate(formula, tuple(by_name[key] for key in right), full)
        return _comparison(original, revised, radices, strides, size)


def brief(delta):
    """Read only bounded summary counts from externally supplied reports."""
    unknown = dict(verdict="unknown")
    if type(delta) is not dict or delta.get("complete") is not True:
        return unknown
    counts = {k: delta.get(k) for k in ("rows", "same", "different", "whereChanged")}
    if not all(type(v) is int and 0 <= v <= 65536 for v in counts.values()):
        return unknown
    expected = "different" if counts["different"] else "equal"
    if (not counts["rows"] or counts["same"] + counts["different"] != counts["rows"]
            or counts["whereChanged"] > counts["different"] or type(delta.get("verdict")) is not str
            or delta["verdict"] != expected):
        return unknown
    return dict(verdict=expected, **counts)
