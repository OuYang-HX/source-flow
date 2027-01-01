"""Structural SQL value dependencies, without a catalog or database connection."""
from dataclasses import dataclass

from tree_sitter import Node

from . import sql_window
from .argument_sources import _at
from .decision_errors import Exhausted, Unsupported, is_strict
from .model import children
from .sql_columns import _Query, _columns, _distinct, _key, _ref
from .sql_rowsets import RowSets, Scope
from .sql_projection import (_Budget, _NUMBER, _STRING, _Unknown, _budget, _items,
                             _kinds, _need, _parts, _tokens)


_LIMIT = "SQL lineage budget exceeded"
_SCOPE = "expected unambiguous SQL value sources"
_EXPR = "unverified SQL value expression"
_ASSUMPTIONS = ("valid PostgreSQL SELECT or INSERT SELECT with ordinary scalar columns",
                "structural projection references, including CASE conditions and aggregate FILTER predicates",
                "inline window partition and order keys included, row counts do not name columns",
                "outer row selection, ordering, grouping, function internals and implicit effects excluded",
                "labels are logical output names unless INSERT specifies target columns")
_OPERATORS = {"+", "-", "*", "/", "%", "||", "=", "<", "<=", ">", ">=", "!=", "<>",
              "keyword_and", "keyword_or", "keyword_is", "is_not", "distinct_from", "not_distinct_from"}
_CASTS = {"smallint", "int", "integer", "bigint", "real", "float", "boolean", "bool", "text",
          "char", "varchar", "numeric", "decimal", "date", "timestamp", "time", "keyword_text"}
_CLOCK = frozenset({b"current_date", b"current_time", b"current_timestamp", b"localtime", b"localtimestamp"})


@dataclass(eq=False, slots=True)
class _Branches:
    values: tuple


def _operands(node, casts=_CASTS):
    parts = _parts(node)
    kind = node.type
    if kind == "literal":
        data = node.text
        _need(_NUMBER.fullmatch(data) or _STRING.fullmatch(data)
              or data.lower() in {b"true", b"false", b"null"}, _EXPR)
        return ()
    if kind == "parenthesized_expression" and len(parts) == 3:
        _need(parts[0].type == "(" and parts[-1].type == ")", _EXPR)
        return parts[1:2]
    if kind == "binary_expression" and len(parts) == 3 and (
            parts[1].type in _OPERATORS or parts[1].type == "op_other" and parts[1].text == b"||"):
        return parts[::2]
    if kind == "unary_expression" and len(parts) == 2 and parts[0].type in {"+", "-", "keyword_not"}:
        return parts[1:]
    if kind == "cast":
        if len(parts) == 3 and parts[1].type == "::" and parts[2].type in casts:
            return parts[:1]
        _need(len(parts) == 6 and _kinds(parts[:2]) == ("keyword_cast", "(")
              and parts[3].type == "keyword_as" and parts[4].type in casts
              and parts[5].type == ")", _EXPR)
        return parts[2:3]
    if kind == "case":
        _need(parts[0].type == "keyword_case" and parts[-1].type == "keyword_end", _EXPR)
        return tuple(x for x in parts[1:-1] if x.type not in {"keyword_when", "keyword_then", "keyword_else"})
    if kind == "invocation":
        return sql_window.arguments(parts)
    if kind == "window_function":
        return sql_window.operands(parts)
    raise _Unknown(_EXPR)


def _projection_name(value, fallback, casts=_CASTS):
    # A direct cast or parentheses preserve a strong field or function name.
    while value.type in ("cast", "parenthesized_expression"):
        value, = _operands(value, casts)
    if value.type == "field":
        return value.child_by_field_name("name") or fallback
    if value.type == "window_function":
        value = _parts(value)[0]
    if value.type == "invocation":
        call = _parts(value)
        _need(call, _EXPR)
        _ref(call[0])
        return _parts(call[0])[0]
    return fallback


def _relations(node, using=None):
    parts = _parts(node)
    _need(_kinds(parts[:2]) == ("keyword_from", "relation"), _SCOPE)
    yield parts[1]
    rest = parts[2:]
    while rest:
        if _kinds(rest[:2]) == (",", "relation"):
            yield rest[1]
            rest = rest[2:]
        elif rest[0].type == "join":
            join = _parts(rest[0])
            kinds = _kinds(join)
            _need("keyword_join" in kinds, _SCOPE)
            pos = kinds.index("keyword_join")
            _need(kinds[:pos] in {(), ("keyword_inner",), ("keyword_cross",),
                                  ("keyword_left",), ("keyword_right",), ("keyword_full",),
                                  ("keyword_left", "keyword_outer"), ("keyword_right", "keyword_outer"),
                                  ("keyword_full", "keyword_outer")}, _SCOPE)
            tail = join[pos+1:]
            _need(tail and tail[0].type == "relation", _SCOPE)
            if len(tail) == 3 and tail[1].type == "keyword_using":
                _need(using is not None and "keyword_cross" not in kinds, _SCOPE)
                using.append(_columns(tail[2]))
            else:
                _need(len(tail) == 1 or len(tail) == 3 and tail[1].type == "keyword_on", _SCOPE)
            yield tail[0]
            rest = rest[1:]
        else:
            _need(all(x.type in {"where", "group_by", "having", "order_by", "limit", "offset"}
                      for x in rest), _SCOPE)
            return


def _qualified(reference):
    parts = _parts(reference)
    _need(reference.type == "object_reference" and _kinds(parts) in {
        ("identifier",), ("identifier", ".", "identifier")}, _SCOPE)
    return b".".join(_key(item) for item in parts[::2])


def _lookup(scope, qualifier):
    name = _qualified(qualifier)
    source = scope.get(name.rsplit(b".", 1)[-1])
    if b"." in name:
        _need(isinstance(source, Node) and _qualified(source) == name
              and source.parent.child_by_field_name("alias") is None, _SCOPE)
    _need(source is not None, _SCOPE)
    return source


def _bare_select(parts):
    while len(parts) >= 3 and parts[0].type == "(" and parts[-1].type == ")":
        parts = parts[1:-1]
    return parts


class _Lineage(_Query):
    width = 32
    kind = "sql-lineage"
    casts = _CASTS
    delimited = False

    def physical_star(self, value, table):
        raise _Unknown("physical wildcard needs a catalog")

    def bare_source(self, scope, key):
        _need(len(scope) == 1 and key not in scope, _SCOPE)
        return next(iter(scope.values()))

    def __init__(self, file, *, track_rows):
        super().__init__(file, None)
        self.merged = 0
        self.visible = {}
        self.rows = RowSets() if track_rows else None

    def derived_name(self, alias, relation):
        return _key(alias) if alias else relation

    def table_name(self, base):
        return _qualified(base)

    def table(self, base, owner, names, relation):
        _need(not names, "physical column renaming needs a catalog")
        return base

    def relations(self, node, scope):
        return _relations(node)

    def source(self, node):
        scope = Scope() if self.rows else {}
        if node:
            for relation in self.relations(node, scope):
                owner, value = self.relation(relation)
                _need(owner not in scope, "duplicate SQL relation alias")
                _budget(len(scope) < 8, _LIMIT)
                scope[owner] = value
                if self.rows:
                    base = _parts(relation)[0]
                    name = None if base.type == "subquery" else _qualified(base)
                    self.rows.relation(scope, base, name, self.ctes)
        self.visible[id(scope)] = self.ctes.copy()
        return scope

    def terms(self, select):
        parts = _parts(select)
        _need(_kinds(parts) in {("keyword_select", "select_expression"),
                                ("keyword_select", "keyword_distinct", "select_expression")}, _SCOPE)
        terms = _items(_parts(parts[-1]), "term")
        _budget(len(terms) <= self.width, _LIMIT)
        return terms

    def project(self, terms, scope, names, export):
        if self.rows:
            self.rows.selects[terms[0].parent.parent] = scope.tables
        values = []
        for term in terms:
            value, frame, alias = self.term(term, scope)
            if value.type == "all_fields":
                _need(alias == term, _SCOPE)
                parts = _parts(value)
                if _kinds(parts) == ("*",):
                    sources = list(scope.values())
                    _need(sources, _SCOPE)
                else:
                    _need(_kinds(parts) == ("object_reference", ".", "*"), _SCOPE)
                    sources = [_lookup(scope, parts[0])]
                for source in sources:
                    if isinstance(source, Node):
                        # An outer named read can cross a transparent wildcard.
                        # Never invent a complete heading for a physical table.
                        if export and len(terms) == len(sources) == 1 and not names:
                            return source
                        _budget(len(values) < self.width, _LIMIT)
                        values.append(self.physical_star(value, source))
                        continue
                    _budget(len(values) + len(source) <= self.width, _LIMIT)
                    values.extend(source.values())
            else:
                if alias == term:
                    alias = _projection_name(value, term, self.casts)
                values.append((value, frame, alias))
            _budget(len(values) <= self.width, _LIMIT)
        return self.heading_values(values, names, export)

    def layout(self, parts, *, export=False, names=(), boundary=None):
        owner = parts[0].parent if parts and export and self.rows else None
        parts = _bare_select(parts)
        if _kinds(parts) != ("set_operation",):
            result = super().layout(parts, export=export, names=names)
            if owner:
                self.rows.export(owner, self.rows.selects[parts[0]], _key)
            return result
        # UNION takes its headings from the first arm, and its values by ordinal.
        tail, arms = _parts(parts[0]), []
        tables = {}
        while True:
            _need(tail, _SCOPE)
            n = next((i for i, t in enumerate(tail) if t.type == "keyword_union"), len(tail))
            terms = _bare_select(tail[:n])
            arm = super().layout(terms, names=() if arms else names)
            if owner:
                tables.update(self.rows.selects[terms[0]])
            _need(all(alias.type != "*" for _, _, alias in arm),
                  "set operation needs known projection widths")
            _need(not arms or len(arms[0]) == len(arm), _SCOPE)
            arms.append(arm)
            tail = tail[n:]
            if not tail:
                break
            _need(tail[0].type == "keyword_union", _SCOPE)
            tail = tail[2:] if _kinds(tail[1:2]) == ("keyword_all",) else tail[1:]
        if owner:
            self.rows.export(owner, tables, _key)
        outputs = [(_Branches(items), None, items[0][2]) for items in zip(*arms, strict=True)]
        return _distinct(((v[2], v) for v in outputs), key=self.column_key) if export else outputs

    def query(self, statement):
        parts = self.body(_parts(statement))
        target, names = None, ()
        if _kinds(parts) == ("insert",):
            raw = _parts(parts[0])
            _need(_kinds(raw[:3]) == ("keyword_insert", "keyword_into", "object_reference"), _SCOPE)
            target, parts = raw[2], raw[3:]
            _qualified(target)
            if parts and parts[0].type == "list":
                names, parts = _columns(parts[0]), parts[1:]
                _distinct(((name, None) for name in names), key=self.column_key)
            parts = self.body(parts)
        values = self.layout(parts, names=names)
        _need(not names or len(names) == len(values), "unverified INSERT target width")
        return target, names, values

    def field(self, node, scope, depth):
        parts = _parts(node)
        if len(parts) == 1:
            if parts[0].type == "identifier" and parts[0].text.lower() in _CLOCK:
                return {}
            source = self.bare_source(scope, _key(parts[0]))
        else:
            _need(_kinds(parts) == ("object_reference", ".", "identifier"), _SCOPE)
            source = _lookup(scope, parts[0])
        return self.column(source, _key(parts[-1]), parts[-1], depth)

    def column(self, source, key, leaf, depth):
        _need(source is not None, _SCOPE)
        if isinstance(source, Node):
            return {(source, key): leaf}
        _need(isinstance(source, dict) and key in source, _SCOPE)
        value, inner, _ = source[key]
        return self.resolve(value, inner, depth+1)

    def scalar(self, node, outer):
        parts = _parts(node)
        _need(len(parts) >= 3 and parts[0].type == "(" and parts[-1].type == ")", _EXPR)
        body = parts[1:-1]
        _need(_kinds(body) in (("select",), ("select", "from")), _EXPR)
        # Lazy expansion must not see later siblings in a WITH list.
        saved = self.ctes
        try:
            self.ctes = self.visible[id(outer)]
            terms = self.layout(body)
        finally:
            self.ctes = saved
        _need(len(terms) == 1, _EXPR)
        value, frame, _ = terms[0]
        if len(body) == 1:
            return value, outer
        return self.scalar_source(value, frame, body, outer)

    def scalar_source(self, value, frame, body, outer):
        # Assume the ordinary single-row aggregates only. An unqualified
        # read from an unknown inner schema might refer to an outer field.
        _need(value.type == "invocation" and _ref(_parts(value)[0]) in sql_window.AGGREGATES, _EXPR)
        _need(not any(t.type == "group_by" for t in _parts(body[1])), _EXPR)
        if outer:
            stack = [value]
            while stack:
                item = stack.pop()
                _need(item.type != "subquery" and (item.type != "field" or len(_parts(item)) == 3), _SCOPE)
                stack.extend(item.named_children)
        return value, frame

    def resolve(self, value, scope, depth=0):
        _budget(depth <= 32, _LIMIT)
        if value in self.ids:
            _need(self.ids[value] is not None, _SCOPE)
            return self.ids[value]
        _budget(len(self.ids) < 256, _LIMIT)
        self.ids[value] = None
        if isinstance(value, _Branches):
            items = ((v, s) for v, s, _ in value.values)
        elif value.type == "subquery":
            items = (self.scalar(value, scope),)
        elif value.type == "all_fields":
            # Projection stars have already been expanded. Only COUNT(*) may
            # pass this marker through the operand walker.
            _need(self.rows and value.parent and value.parent.parent
                  and value.parent.parent.type == "invocation"
                  and _ref(_parts(value.parent.parent)[0]) == b"count", _EXPR)
            result = {(value, None): self.rows.evidence(value, self.file)}
            self.ids[value] = result
            return result
        elif value.type == "field" or (self.delimited and value.type=="literal" and value.text.startswith(b'"')):
            result = self.field(value, scope, depth)
            self.ids[value] = result
            return result
        else:
            items = ((v, scope) for v in _operands(value, self.casts))
        result = {}
        for child, frame in items:
            refs = self.resolve(child, frame, depth+1)
            self.merged += len(refs)
            _budget(self.merged <= 2048, _LIMIT)
            result.update(refs)
        self.ids[value] = result
        return result

    def output(self, value, scope, label):
        _key(label)
        return self.resolve(value, scope), {}

    def answer(self, node, statement):
        target, names, values = self.query(statement)
        outputs, total = [], 0
        for value, scope, label in values:
            refs, extra = self.output(value, scope, label)
            total += len(refs)
            _budget(total <= 256, _LIMIT)
            expressions = [v for v, _, _ in value.values] if isinstance(value, _Branches) else [value]
            outputs.append(dict(label=_at(self.file, label), **extra,
                                expressions=[_at(self.file, n) for n in expressions],
                                sources=[dict(table=_at(self.file, t), column=_at(self.file, col))
                                         for (t, key), col in refs.items() if key is not None]))
            markers = [proof for (_, key), proof in refs.items() if key is None]
            if markers:
                total += sum(len(m["tables"]) for m in markers)
                _budget(total <= 256, _LIMIT)
                outputs[-1]["rowSets"] = markers
        return dict(kind=self.kind, complete=True, reasons=[], site=_at(self.file, node),
                    target=_at(self.file, target) if target else None, explicitTargetColumns=bool(names),
                    outputs=outputs, assumptions=list(_ASSUMPTIONS))


def describe(flow, file, node, unit, *, query=_Lineage):
    try:
        ev = flow.ev
        _need(isinstance(node, Node) and getattr(unit, "lang", None) == ev.language_of(file) == "sql"
              and getattr(unit, "node", None) == ev.root_of(file), "expected a parsed SQL snapshot")
        _budget(node.descendant_count <= 4096 and node.end_byte-node.start_byte <= 262144, _LIMIT)
        statement = children(node)[0] if node.type == "program" and len(children(node)) == 1 else node
        # exact_node chooses the innermost match when a statement has a
        # single child (e.g. INSERT or UNION). Never widen the requested span.
        while statement.type != "statement" and statement.parent and statement.parent.byte_range == statement.byte_range:
            statement = statement.parent
        _need(statement.type == "statement" and statement.parent == unit.node and not statement.has_error,
              "expected one complete outer SQL statement")
        _tokens(node, ev._data[file], scoped=True, cast_aliases=True)
        return query(file, track_rows=b"*" in node.text).answer(node, statement)
    except (_Unknown, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, _Unknown) else _LIMIT
        if is_strict():
            raise (Exhausted if isinstance(exc, (_Budget, RecursionError)) else Unsupported)(reason) from exc
        return dict(kind=query.kind, complete=False, reasons=[reason], target=None,
                    explicitTargetColumns=False, outputs=[], assumptions=[])
