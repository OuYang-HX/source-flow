"""Structural SQL value dependencies, without a catalog or database connection."""
from dataclasses import dataclass

from tree_sitter import Node

from .argument_sources import _at
from .decision_errors import Exhausted, Unsupported, is_strict
from .model import children
from .sql_columns import _Query, _columns, _distinct, _key, _ref
from .sql_projection import (_Budget, _NUMBER, _STRING, _Unknown, _budget, _items,
                             _kinds, _need, _parts, _tokens)


_LIMIT = "SQL lineage budget exceeded"
_SCOPE = "expected unambiguous SQL value sources"
_EXPR = "unverified SQL value expression"
_ASSUMPTIONS = ("valid PostgreSQL SELECT or INSERT SELECT with ordinary scalar columns",
                "structural projection references, including CASE conditions",
                "row selection, ordering, grouping, function internals and implicit effects excluded",
                "labels are logical output names unless INSERT specifies target columns")
_OPERATORS = {"+", "-", "*", "/", "%", "||", "=", "<", "<=", ">", ">=", "!=", "<>",
              "keyword_and", "keyword_or", "keyword_is"}
_CASTS = {"smallint", "int", "integer", "bigint", "real", "float", "boolean", "bool", "text",
          "char", "varchar", "numeric", "decimal", "date", "timestamp", "time"}


@dataclass(eq=False, slots=True)
class _Branches:
    values: tuple


def _operands(node):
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
    if kind == "binary_expression" and len(parts) == 3 and parts[1].type in _OPERATORS:
        return parts[::2]
    if kind == "unary_expression" and len(parts) == 2 and parts[0].type in {"+", "-", "keyword_not"}:
        return parts[1:]
    if kind == "cast":
        if len(parts) == 3 and parts[1].type == "::" and parts[2].type in _CASTS:
            return parts[:1]
        _need(len(parts) == 6 and _kinds(parts[:2]) == ("keyword_cast", "(")
              and parts[3].type == "keyword_as" and parts[4].type in _CASTS
              and parts[5].type == ")", _EXPR)
        return parts[2:3]
    if kind == "case":
        _need(parts[0].type == "keyword_case" and parts[-1].type == "keyword_end", _EXPR)
        return tuple(x for x in parts[1:-1] if x.type not in {"keyword_when", "keyword_then", "keyword_else"})
    if kind == "invocation":
        _need(len(parts) >= 4 and parts[1].type == "(" and parts[-1].type == ")", _EXPR)
        _ref(parts[0])
        args = tuple(_parts(t) for t in _items(parts[2:-1], "term"))
        _need(all(len(arg) == 1 for arg in args), _EXPR)
        return tuple(arg[0] for arg in args)
    raise _Unknown(_EXPR)


def _relations(node):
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
            _need(tail and tail[0].type == "relation" and
                  (len(tail) == 1 or len(tail) == 3 and tail[1].type == "keyword_on"), _SCOPE)
            yield tail[0]
            rest = rest[1:]
        else:
            _need(all(x.type in {"where", "group_by", "having", "order_by", "limit", "offset"}
                      for x in rest), _SCOPE)
            return


class _Lineage(_Query):
    width = 32

    def __init__(self, file):
        super().__init__(file, None)
        self.merged = 0

    def table(self, base, owner, names, relation):
        _need(not names, "physical column renaming needs a catalog")
        return base

    def source(self, node):
        scope = {}
        if node:
            for relation in _relations(node):
                owner, value = self.relation(relation)
                _need(owner not in scope, "duplicate SQL relation alias")
                _budget(len(scope) < 8, _LIMIT)
                scope[owner] = value
        return scope

    def layout(self, parts, *, export=False, names=(), boundary=None):
        if _kinds(parts) != ("set_operation",):
            return super().layout(parts, export=export, names=names)
        # UNION takes its headings from the first arm, and its values by ordinal.
        tail, arms = _parts(parts[0]), []
        while True:
            _need(tail and tail[0].type == "select", _SCOPE)
            n = 2 if _kinds(tail[1:2]) == ("from",) else 1
            arm = super().layout(tail[:n], names=() if arms else names)
            _need(not arms or len(arms[0]) == len(arm), _SCOPE)
            arms.append(arm)
            tail = tail[n:]
            if not tail:
                break
            _need(tail[0].type == "keyword_union", _SCOPE)
            tail = tail[2:] if _kinds(tail[1:2]) == ("keyword_all",) else tail[1:]
        outputs = [(_Branches(items), None, items[0][2]) for items in zip(*arms, strict=True)]
        return _distinct((v[2], v) for v in outputs) if export else outputs

    def query(self, statement):
        parts = self.body(_parts(statement))
        target, names = None, ()
        if _kinds(parts) == ("insert",):
            raw = _parts(parts[0])
            _need(_kinds(raw[:3]) == ("keyword_insert", "keyword_into", "object_reference"), _SCOPE)
            target, parts = raw[2], raw[3:]
            _ref(target)
            if parts and parts[0].type == "list":
                names, parts = _columns(parts[0]), parts[1:]
                _distinct((name, None) for name in names)
            parts = self.body(parts)
        values = self.layout(parts, names=names)
        _need(not names or len(names) == len(values), "unverified INSERT target width")
        return target, names, values

    def field(self, node, scope, depth):
        parts = _parts(node)
        if len(parts) == 1:
            _need(len(scope) == 1 and _key(parts[0]) not in scope, _SCOPE)
            source = next(iter(scope.values()))
        else:
            _need(_kinds(parts) == ("object_reference", ".", "identifier"), _SCOPE)
            source = scope.get(_ref(parts[0]))
        key = _key(parts[-1])
        _need(source is not None, _SCOPE)
        if isinstance(source, Node):
            return {(source, key): parts[-1]}
        _need(key in source, _SCOPE)
        value, inner, _ = source[key]
        return self.resolve(value, inner, depth+1)

    def resolve(self, value, scope, depth=0):
        _budget(depth <= 32, _LIMIT)
        if value in self.ids:
            _need(self.ids[value] is not None, _SCOPE)
            return self.ids[value]
        _budget(len(self.ids) < 256, _LIMIT)
        self.ids[value] = None
        if isinstance(value, _Branches):
            items = ((v, s) for v, s, _ in value.values)
        elif value.type == "field":
            result = self.field(value, scope, depth)
            self.ids[value] = result
            return result
        else:
            items = ((v, scope) for v in _operands(value))
        result = {}
        for child, frame in items:
            refs = self.resolve(child, frame, depth+1)
            self.merged += len(refs)
            _budget(self.merged <= 2048, _LIMIT)
            result.update(refs)
        self.ids[value] = result
        return result

    def answer(self, node, statement):
        target, names, values = self.query(statement)
        outputs, total = [], 0
        for value, scope, label in values:
            _key(label)
            refs = self.resolve(value, scope)
            total += len(refs)
            _budget(total <= 256, _LIMIT)
            expressions = [v for v, _, _ in value.values] if isinstance(value, _Branches) else [value]
            outputs.append(dict(label=_at(self.file, label),
                                expressions=[_at(self.file, n) for n in expressions],
                                sources=[dict(table=_at(self.file, t), column=_at(self.file, col))
                                         for (t, _), col in refs.items()]))
        return dict(kind="sql-lineage", complete=True, reasons=[], site=_at(self.file, node),
                    target=_at(self.file, target) if target else None, explicitTargetColumns=bool(names),
                    outputs=outputs, assumptions=list(_ASSUMPTIONS))


def describe(flow, file, node, unit):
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
        _tokens(node, ev._data[file], scoped=True)
        return _Lineage(file).answer(node, statement)
    except (_Unknown, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, _Unknown) else _LIMIT
        if is_strict():
            raise (Exhausted if isinstance(exc, (_Budget, RecursionError)) else Unsupported)(reason) from exc
        return dict(kind="sql-lineage", complete=False, reasons=[reason], target=None,
                    explicitTargetColumns=False, outputs=[], assumptions=[])
