"""PostgreSQL column lineage on one explicit, named input boundary.

Bind output headings in order. Build expression nodes only on the selected
backward paths. No database access, catalog lookups or SQL execution.
"""
from .argument_dependency import _compare, dependencies, indices, unknown
from .argument_sources import _at
from .decision_errors import Unsupported
from .local_components import _LINKS, _NODES
from .model import children
from .sql import _terms
from .sql_projection import (_Budget, _Unknown, _budget, _items, _kinds, _name,
                             _need, _parts, _tokens)

_LAYOUT = "expected one ordinary source and unambiguous explicit column headings"
_LIMIT = "SQL column dependency budget exceeded"


def _key(node):
    _need(node and node.type == "identifier" and node.text.isascii() and not node.text.startswith(b'"'), _LAYOUT)
    return _name(node)


def _ref(node):
    parts = _parts(node)
    _need(node.type == "object_reference" and len(parts) == 1, _LAYOUT)
    return _key(parts[0])


def _distinct(pairs):
    result = {}
    for name, value in pairs:
        token = _key(name)
        _need(token not in result, "duplicate SQL column heading")
        result[token] = value
    return result


class _Query:
    def __init__(self, file, entry):
        self.file = file
        self.boundary = entry.lower().encode()
        self.ctes, self.ids, self.nodes = {}, {}, []
        self.entry = None
        self.blocks = self.links = 0

    def bind(self, site, names):
        _need(not self.entry and 1 <= len(names) <= 8, "expected one explicit SQL input list")
        self.entry, self.slots = site, names
        return _distinct((name, (name, None, name)) for name in names)

    def source(self, node):
        parts = _parts(node)
        _need(_kinds(parts) == ("keyword_from", "relation"), _LAYOUT)
        relation = parts[1]
        terms = _parts(relation)
        alias = relation.child_by_field_name("alias")
        base = terms[0]
        rest = terms[1:]
        if alias:
            if rest and rest[0].type == "keyword_as":
                rest = rest[1:]
            _need(rest and rest[0] == alias, _LAYOUT)
            rest = rest[1:]
        if base.type == "subquery":
            nested = _parts(base)
            _need(alias and not rest and len(nested) >= 3 and nested[0].type == "(" and nested[-1].type == ")", _LAYOUT)
            cols = self.layout(nested[1:-1], export=True)
            return _key(alias), cols
        name = _ref(base)
        if rest:
            _need(len(rest) == 1 and rest[0].type == "list" and alias and _key(alias) == self.boundary
                  and name not in self.ctes, _LAYOUT)
            columns = _parts(rest[0])
            _need(columns and columns[0].type == "(" and columns[-1].type == ")", _LAYOUT)
            names = []
            for col in _items(columns[1:-1], "column"):
                _need(len(_parts(col)) == 1, _LAYOUT)
                names.append(_parts(col)[0])
            return self.boundary, self.bind(relation, names)
        _need(name in self.ctes, "SQL source has no declared columns")
        return _key(alias) if alias else name, self.ctes[name]

    def layout(self, parts, *, export=False, names=(), boundary=None):
        self.blocks += 1
        _budget(self.blocks <= 8, _LIMIT)
        _need(_kinds(parts) in (("select", "from"), ("select",)), _LAYOUT)
        select = parts[0]
        _need(_kinds(_parts(select)) == ("keyword_select", "select_expression"), _LAYOUT)
        terms = _terms(select)
        _need(1 <= len(terms) <= 8 and (not names or len(names) == len(terms)), _LAYOUT)
        if boundary:
            if len(parts) == 2:
                src = _parts(parts[1])
                _need(_kinds(src) == ("keyword_from", "relation"), _LAYOUT)
                tables = _parts(src[1])
                _need(_kinds(tables) in (("object_reference",), ("object_reference", "identifier"),
                                         ("object_reference", "keyword_as", "identifier")), _LAYOUT)
                _ref(tables[0])
            return self.bind(boundary, names)
        _need(len(parts) == 2, _LAYOUT)
        scope = self.source(parts[1])
        outputs = []
        for i, term in enumerate(terms):
            expr = term.child_by_field_name("value")
            alias = term.child_by_field_name("alias")
            tokens = _parts(term)
            _need(tokens == (expr,) or alias and (tokens == (expr, alias) or
                  len(tokens) == 3 and tokens[0] == expr and tokens[1].type == "keyword_as"
                  and tokens[2] == alias), _LAYOUT)
            name = names[i] if names else alias
            if not name and expr.type == "field":
                name = expr.child_by_field_name("name")
            outputs.append((name, (expr, scope, name or term)))
        if export:
            return _distinct(outputs)
        return [value for _, value in outputs]

    def heading(self, statement):
        parts = _parts(statement)
        if parts and parts[0].type == "keyword_with":
            parts = parts[1:]
            while True:
                _need(parts and parts[0].type == "cte", _LAYOUT)
                cte, parts = parts[0], parts[1:]
                items = _parts(cte)
                _need(len(items) >= 5 and _kinds(items[-4:]) == ("keyword_as", "(", "statement", ")"), _LAYOUT)
                name = _key(items[0])
                _need(name not in self.ctes, "duplicate SQL relation")
                names = ()
                if len(items) > 5:
                    _need(items[1].type == "(" and items[-5].type == ")", _LAYOUT)
                    names = _items(items[2:-5], "identifier")
                self.ctes[name] = self.layout(_parts(items[-2]), export=True, names=names,
                                              boundary=cte if name == self.boundary else None)
                if not parts or parts[0].type != ",":
                    break
                parts = parts[1:]
        outputs = self.layout(parts)
        _need(self.entry, "missing named SQL input")
        return outputs

    def visit(self, node, scope, depth=0):
        _budget(depth <= 32, _LIMIT)
        if node in self.ids:
            return self.ids[node]
        idx = len(self.nodes)
        _budget(idx < _NODES, _LIMIT)
        self.ids[node] = idx
        row = dict(id=idx, site=_at(self.file, node))
        self.nodes.append(row)
        raw = _parts(node)
        refs = []
        if scope is None:
            row.update(kind="parameter", index=self.slots.index(node), open=True)
        elif node.type == "field":
            owner, cols = scope
            _need(len(raw) == 1 or len(raw) == 3 and raw[1].type == "." and _ref(raw[0]) == owner,
                  "unknown SQL qualifier")
            key = _key(raw[-1])
            _need(key in cols, "SQL name outside the supplied projection")
            refs.append(cols[key])
            row.update(kind="read")
        elif node.type == "parenthesized_expression" and len(raw) == 3 and _kinds(raw)[::2] == ("(", ")"):
            refs.append((raw[1], scope, None))
            row.update(kind="group")
        elif node.type == "binary_expression" and len(raw) == 3 and raw[1].type in {"+", "-", "*"}:
            refs.extend((x, scope, None) for x in raw[::2])
            row.update(kind="binary", operator=raw[1].type)
        else:
            _need(node.type == "literal" and node.text.removeprefix(b"-").isdigit(),
                  "unverified SQL projection expression")
            row.update(kind="literal", literalKind="integer")
        self.links += len(refs)
        _budget(self.links <= _LINKS, _LIMIT)
        if refs:
            row["edges"] = []
            for child, frame, proof in refs:
                edge = dict(to=self.visit(child, frame, depth+1))
                if proof:
                    edge["definition"] = _at(self.file, proof)
                row["edges"].append(edge)
        return idx


def describe(ev, file, node, lang, *, contract, _plans=None):
    try:
        _need(lang == "sql" and node is not None, "expected a SQL SELECT statement")
        _budget(node.descendant_count <= 4096 and node.end_byte-node.start_byte <= 262144, _LIMIT)
        statement = node
        if node.type == "program" and len(children(node)) == 1:
            statement = children(node)[0]
        _need(statement.type == "statement" and statement.parent.type == "program" and not node.has_error,
              "expected one complete outer SQL statement")
        _tokens(node, ev._data[file], scoped=True)
        q = _Query(file, contract["entry"])
        outputs = q.heading(statement)
        inputs, mask = contract["inputMask"], contract["outputMask"]
        slots = [_at(file, t) for t in q.slots]
        indices(inputs, len(slots))
        roots = [q.visit(*outputs[k][:2]) for k in indices(mask, len(outputs))]
        vectors = dependencies(q.nodes, range(len(q.nodes)), slots)[0]
        for row, value in zip(q.nodes, vectors, strict=True):
            row["comparison"] = "parameter-component" if value else "literal-only"
        result = [vectors[i] for i in roots]
    except (_Budget, RecursionError) as exc:
        return dict(unknown(str(exc) or _LIMIT), status="exhausted")
    except (_Unknown, Unsupported) as exc:
        return unknown(str(exc) or _LAYOUT)
    return dict(kind="argument-dependency", scope="sql-projection-components", complete=True, status="solved",
                comparison=_compare(inputs, result), selection="columns", reasons=[], site=_at(file, node),
                entry=_at(file, q.entry), parameters=slots, arguments=[_at(file, e) for e, _, _ in outputs],
                inputMask=inputs, outputMask=mask, dependencies=result, nodes=q.nodes, roots=roots, root=0,
                openParameters=sum(r["kind"] == "parameter" for r in q.nodes), indexUsed=False, invocations=0,
                assumptions=["PostgreSQL unquoted names and explicit column positions",
                             "structural value paths only, no row, order, type or schema inference"])
