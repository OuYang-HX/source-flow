"""SQLite string expressions, scoped to a SELECT and its supplied projections."""
from __future__ import annotations

from tree_sitter import Node

from .model import MAX_LENGTH, Value, children, concat, join, literal, step, text, traced, unknown
from .snapshot import Memo


def _string(node: Node) -> Value:
    raw = text(node)
    if not (len(raw) >= 2 and raw[0] == raw[-1] == "'"):
        return unknown("expected a single-quoted SQL string")
    if len(raw) > 2 * MAX_LENGTH + 2:
        return unknown("string length limit exceeded")
    body = raw[1:-1]
    if "'" in body.replace("''", "") or "\0" in body:
        return unknown("unsupported SQL literal")
    return literal(body.replace("''", "'"))


def _name(node: Node | None) -> str | None:
    if node is None or node.type != "identifier":
        return None
    raw = node.text.decode()
    if raw.startswith('"') and raw.endswith('"'):
        raw = raw[1:-1].replace('""', '"')
    elif not raw.isidentifier():
        return None
    # SQLite folds ASCII names, not arbitrary Unicode code points.
    return "".join(c.lower() if "A" <= c <= "Z" else c for c in raw) or None


def _owner(node: Node) -> Node | None:
    while node is not None:
        if node.type == "select_expression":
            return node.parent
        if node.type in {"statement", "subquery", "select"}:
            break
        node = node.parent
    return None


def _source(select: Node) -> Node | None:
    # FROM is a sibling of SELECT in this grammar. Stop at the next UNION.
    part = select.next_named_sibling
    while part and part.is_extra:
        part = part.next_named_sibling
    if not part or part.type != "from":
        return None
    terms = children(part)
    if any(t.type not in {"keyword_from", "relation", "where", "order_by", "limit",
                           "group_by", "having", "offset"} for t in terms):
        return None
    relations = [t for t in terms if t.type == "relation"]
    return relations[0] if len(relations) == 1 else None


def _cte(select: Node, name: str) -> Node | None:
    node = select.parent
    while node and node.type != "program":
        if node.type in {"statement", "subquery"}:
            parts = children(node)
            if any(p.type == "keyword_recursive" for p in parts):
                return None
            matches = [p for p in parts if p.type == "cte" and _name(children(p)[0]) == name]
            if matches:
                return matches[0] if len(matches) == 1 else None
        node = node.parent
    return None


def _terms(select: Node) -> list[Node]:
    expressions = [n for n in children(select) if n.type == "select_expression"]
    if len(expressions) != 1:
        return []
    terms = children(expressions[0])
    if any(t.type != "term" or not (v := t.child_by_field_name("value"))
           or v.type == "all_fields" for t in terms):
        return []
    return terms


class Index:
    def __init__(self, files, languages):
        self._memo = Memo()

    def _column(self, source: Node, name: str) -> Value:
        names = []
        body = source
        if source.type == "cte":
            names = [_name(p) for p in source.children_by_field_name("argument")]
            body = next((p for p in children(source) if p.type == "statement"), None)
        if body is None:
            return unknown("unsupported SQL source")
        projections = [p for p in children(body) if p.type in {"select", "set_operation"}]
        if len(projections) != 1:
            return unknown("unsupported SQL projection")
        op = projections[0]
        selects = [op]
        if op.type == "set_operation":
            parts = children(op)
            if any(p.type not in {"select", "from", "keyword_union", "keyword_all"} for p in parts):
                return unknown("unsupported SQL set operation")
            selects = [p for p in parts if p.type == "select"]
        if not selects:
            return unknown("missing SQL projection")
        first = _terms(selects[0])
        if not names:
            for term in first:
                alias = term.child_by_field_name("alias")
                v = term.child_by_field_name("value")
                if alias is None and v.type == "field":
                    alias = v.child_by_field_name("name")
                names.append(_name(alias))
        if None in names or name not in names or len(set(names)) != len(names):
            return unknown("unresolved or ambiguous SQL column")
        slot = names.index(name)
        result = None
        for select in selects:
            terms = _terms(select)
            if len(terms) != len(names):
                return unknown("unsupported SQL projection width")
            item = step("column", terms[slot], self._value(terms[slot].child_by_field_name("value")))
            if item.reason:
                return item
            # Each column resolves separately. The same SELECT arm has the
            # same node id throughout this tree, so keep its columns together.
            result = item if result is None else join(result, item, select.id)
            if result.reason:
                return result
        return result

    def _field(self, node: Node) -> Value:
        select = _owner(node)
        relation = _source(select) if select else None
        name = _name(node.child_by_field_name("name"))
        if not relation or not name:
            return unknown("expected a single SQL source with a named column")
        source = children(relation)[0]
        alias = relation.child_by_field_name("alias")
        qualifier = _name(alias)
        if source.type == "object_reference" and len(children(source)) == 1:
            table = _name(source.child_by_field_name("name"))
            if not alias:
                qualifier = table
            source = _cte(select, table) if table else None
        if source is None or source.type not in {"cte", "subquery"}:
            return unknown("external SQL relation")
        parts = children(node)
        if len(parts) != 1:
            ref = parts[0]
            if (len(parts) != 2 or ref.type != "object_reference" or len(children(ref)) != 1
                    or not qualifier or _name(ref.child_by_field_name("name")) != qualifier):
                return unknown("unresolved SQL qualifier")
        return self._memo.resolve((source, name), lambda: self._column(source, name))

    def _call(self, node: Node, depth: int) -> Value:
        parts = children(node)
        ref = parts[0]
        args = parts[1:]
        if (ref.type != "object_reference" or len(children(ref)) != 1 or not args or
                any(arg.type != "term" or len(children(arg)) != 1 for arg in args)):
            return unknown("unsupported SQL function shape")
        name = _name(ref.child_by_field_name("name"))
        if name not in {"concat", "coalesce", "ifnull"}:
            return unknown("unsupported SQL function")
        if (name == "ifnull" and len(args) != 2) or (name == "coalesce" and len(args) < 2):
            return unknown("unsupported SQL function arity")
        result = literal("")
        for arg in args:
            expr = arg.child_by_field_name("value")
            if expr is None:
                return unknown("missing SQL function argument")
            if expr.type == "literal" and expr.text.lower() == b"null":
                continue
            value = self._value(expr, depth + 1)
            if value.reason or name != "concat":
                return value
            result = concat(result, value)
            if result.reason:
                return result
        return result if name == "concat" else unknown("SQL result is NULL")

    @traced(1)
    def _value(self, node: Node, depth: int = 0) -> Value:
        if depth >= 48:
            return unknown("SQL expression depth limit exceeded")
        if node.type == "literal":
            return _string(node)
        if node.type == "field":
            return self._field(node)
        if node.type == "invocation":
            return self._call(node, depth)
        if node.type == "binary_expression":
            op = node.child_by_field_name("operator")
            if op is not None and text(op) == "||":
                left = self._value(node.child_by_field_name("left"), depth + 1)
                if left.reason:
                    return left
                return concat(left, self._value(node.child_by_field_name("right"), depth + 1))
        if node.type == "parenthesized_expression":
            parts = children(node)
            if len(parts) == 1:
                return self._value(parts[0], depth + 1)
        if node.type == "case":
            parts = children(node)
            if not any(p.type == "keyword_else" for p in parts):
                return unknown("SQL CASE may return NULL")
            result = None
            for key, arm in zip(parts, parts[1:]):
                if key.type in {"keyword_then", "keyword_else"}:
                    value = self._value(arm, depth + 1)
                    if value.reason:
                        return value
                    result = value if result is None else join(result, value)
                    if result.reason:
                        return result
            if result is not None:
                return result
        return unknown("unsupported SQL expression: " + node.type)

    def evaluate(self, file: str, targets: list[Node]) -> dict[Node, Value]:
        results = {}
        for target in targets:
            node = target
            if node.type == "identifier" and node.parent and node.parent.type == "field":
                if node.parent.byte_range == node.byte_range:
                    node = node.parent
            results[target] = (self._value(node) if _owner(node)
                               else unknown("expected a SELECT list expression"))
        return results


def evaluate(root: Node, targets: list[Node], language: str) -> dict[Node, Value]:
    return Index({}, {}).evaluate("", targets)
