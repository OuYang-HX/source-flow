"""Optional logical SQL output segments. A physical star never establishes the width."""
from tree_sitter import Node

from .sql_columns import _key
from .sql_lineage import _EXPR, _SCOPE, _Lineage, _qualified
from .sql_projection import _kinds, _need, _parts


class _Mixed(tuple):
    """An ordered heading that can be forwarded wholesale, never indexed by name."""

    def values(self):
        return self


class Segments(_Lineage):
    kind = "sql-output-segments"

    def physical_star(self, value, table):
        # The frame of an unexpanded star is its physical source, not a scope.
        return value, table, _parts(value)[-1]

    def heading_values(self, values, names, export):
        if any(label.type == "*" for _, _, label in values):
            _need(not names, "unknown projection width cannot be renamed by ordinal")
            return _Mixed(values) if export else values
        return super().heading_values(values, names, export)

    def bare_source(self, scope, key):
        # Given a valid binding, a proven column in a complete heading wins.
        # With no match, exactly one unknown heading must remain.
        _need(key not in scope, _SCOPE)
        known, physical = [], []
        for source in scope.values():
            _need(not isinstance(source, _Mixed), _SCOPE)
            if isinstance(source, Node):
                physical.append(source)
            elif key in source:
                known.append(source)
        candidates = known or physical
        _need(len(candidates)==1, _SCOPE)
        return candidates[0]

    def scalar_source(self, value, frame, body, outer):
        # This mode assumes scalar cardinality and an inner binding for bare reads.
        # Missing qualified names never fall through to an enclosing query.
        _need(value.type != "all_fields", _EXPR)
        return value, frame

    def query(self, statement):
        parts = _parts(statement)
        if _kinds(parts) != ("create_table",):
            return super().query(statement)
        raw = _parts(parts[0])
        _need(_kinds(raw) == ("keyword_create", "keyword_table", "object_reference",
                              "keyword_as", "create_query"), _SCOPE)
        target = raw[2]
        _qualified(target)
        return target, (), self.layout(self.body(_parts(raw[4])))

    def output(self, value, scope, label):
        if label.type == "*":
            # A union needs true ordinal columns, not one segment per star.
            _need(isinstance(value,Node) and value.type == "all_fields" and
                  isinstance(scope,Node) and scope.type == "object_reference", _SCOPE)
            return {(scope,b"*"):label}, dict(kind="wildcard")
        expression = label.type == "term"
        if not expression:
            _key(label)
        return self.resolve(value, scope), dict(kind="expression" if expression else "named")

    def answer(self, node, statement):
        result = super().answer(node, statement)
        result["widthKnown"] = not any(row["kind"]=="wildcard" for row in result["outputs"])
        result["assumptions"][0] = "valid PostgreSQL SELECT, INSERT SELECT or CREATE TABLE AS, ordinary columns"
        result["assumptions"][-1:] = [
            "labels are logical names, expression sites or physical stars, not catalog column names",
            "a wildcard stands for a whole unknown-width heading, not an individual column",
            "scalar subqueries yield at most one row and with FROM bind their bare columns locally",
        ]
        return result
