"""Explicit COUNT(*) markers. Row sources follow FROM, not the chosen output fields."""
from .argument_sources import _at
from .sql_projection import _budget, _need, _parts


class Scope(dict):
    """A relation namespace plus the origins of the input rows in this query block."""

    def __init__(self):
        super().__init__()
        self.tables = {}


class RowSets:
    def __init__(self):
        self.selects = {}
        self.named = {}
        self.derived = {}

    def relation(self, scope, base, name, visible):
        if base.type == "subquery":
            _need(base in self.derived, "unbound derived row set")
            scope.tables.update(self.derived[base])
        elif name in visible:
            _need(name in self.named, "unbound common table row set")
            scope.tables.update(self.named[name])
        else:
            scope.tables[base] = None

    def export(self, owner, tables, key):
        if owner.type == "subquery":
            self.derived[owner] = tables
        else:
            _need(owner.type == "statement" and owner.parent and owner.parent.type == "cte",
                  "expected a derived or common table")
            self.named[key(_parts(owner.parent)[0])] = tables

    def evidence(self, wildcard, file):
        select = wildcard.parent
        while select is not None and select.type != "select":
            select = select.parent
        _need(select in self.selects, "missing row scope")
        tables = self.selects[select]
        _budget(len(tables) <= 64, "too many SQL row sources")
        return dict(kind="count-all", site=_at(file, _parts(wildcard)[0]),
                    tables=[_at(file, table) for table in tables])
