"""Closed SQL projections and their input to a simple outer WHERE condition."""
from __future__ import annotations

from tree_sitter import Node

from .domain import Datum, Step, binary, literal
from .model import children
from .scalar import scalar
from .sql import _name, _terms


def _need(condition):
    if not condition:
        raise ValueError("unsupported SQL projection")


def _identifier(node):
    # Quoting rules, non-ASCII case folding and long-name truncation vary.
    _need(node and node.type == "identifier" and node.end_byte - node.start_byte <= 63
          and node.text.isascii() and not node.text.startswith(b'"'))
    key = _name(node)
    # SQLite can resolve TRUE and FALSE as names before treating them
    # as literals. Do not propagate booleans through an ambiguous binding.
    _need(key and key not in {"true", "false"})
    return key


def _alias(node, value):
    alias = node.child_by_field_name("alias")
    parts = children(node)
    if not alias:
        _need(parts == [value])
        return None
    _need(parts == [value, alias] or len(parts) == 3 and parts[0] == value
          and parts[1].type == "keyword_as" and parts[2] == alias)
    return _identifier(alias)


class _Projection:
    def __init__(self, file, target):
        self.file, self.target = file, target
        self.result = None
        self.blocks = 8

    def _expr(self, node, qualifier, row, depth=0):
        _need(depth <= 16)
        parts = children(node)
        if node.type == "literal":
            fact = scalar(node, "sql")
            _need(fact["complete"] and fact["kind"] in {"integer", "string", "boolean", "null"})
            if fact["kind"] == "integer":
                _need(node.text.removeprefix(b"-").isdigit())
            value = literal(fact["value"])
        elif node.type == "field":
            name = node.child_by_field_name("name")
            key = _identifier(name)
            _need(key in row and parts[-1] == name)
            if len(parts) != 1:
                _need(len(parts) == 2 and parts[0].type == "object_reference"
                      and len(children(parts[0])) == 1
                      and _identifier(parts[0].child_by_field_name("name")) == qualifier)
            value = row[key].via({Step(self.file, node, "sql-reference")})
        elif node.type == "parenthesized_expression":
            _need(len(parts) == 1)
            value = self._expr(parts[0], qualifier, row, depth + 1)
        else:
            _need(node.type == "binary_expression" and len(parts) == 2)
            op = node.child_by_field_name("operator")
            _need(op and op.type in {"+", "-", "*"})
            left, right = (self._expr(part, qualifier, row, depth + 1) for part in parts)
            _need(left.kind == right.kind == "integer")
            value = binary(op.type, left, right, "sql")
            _need(value.exact)
        if node == self.target:
            self.result = value
        return value

    def _source(self, parts, ctes):
        _need(len(parts) == 2 and parts[0].type == "keyword_from" and parts[1].type == "relation")
        relation = parts[1]
        terms = children(relation)
        _need(terms)
        source = terms[0]
        alias = _alias(relation, source)
        if source.type == "subquery":
            return alias, self.query(source, ctes)
        _need(source.type == "object_reference" and len(children(source)) == 1)
        name = _identifier(source.child_by_field_name("name"))
        _need(name in ctes)
        return alias or name, ctes[name]

    def _condition(self, where):
        # Only observe the input field, before filtering. A statement with
        # WHERE cannot establish a one-row result for any output projection.
        parts = children(where)
        _need(len(parts) == 2 and parts[0].type == "keyword_where")
        expr = parts[1]
        for _ in range(16):
            if expr.type != "parenthesized_expression":
                break
            nodes = children(expr)
            _need(len(nodes) == 1)
            expr = nodes[0]
        _need(expr == self.target and expr.type == "field")
        return expr

    def query(self, block, ctes, *, outer=False, names=()):
        self.blocks -= 1
        _need(self.blocks >= 0)
        parts = children(block)
        if outer and parts and parts[0].type == "keyword_with":
            parts.pop(0)
            _need(parts and parts[0].type == "cte")
            while parts and parts[0].type == "cte":
                cte = parts.pop(0)
                items = children(cte)
                args = cte.children_by_field_name("argument")
                _need(len(items) == len(args) + 3 and items[1:-2] == args
                      and items[-2].type == "keyword_as" and items[-1].type == "statement")
                key = _identifier(items[0])
                _need(key not in ctes)
                # Resolve only earlier bindings. Forward and recursive names
                # are absent while checking this entire SELECT.
                ctes[key] = self.query(items[-1], ctes, names=args)
        _need(1 <= len(parts) <= 2 and parts[0].type == "select")
        qualifier, row, condition = None, {}, None
        if len(parts) == 2:
            _need(parts[1].type == "from")
            source = children(parts[1])
            if outer and len(source) == 3 and source[-1].type == "where":
                condition = self._condition(source.pop())
            qualifier, row = self._source(source, ctes)
        select = parts[0]
        _need([c.type for c in children(select)] == ["keyword_select", "select_expression"])
        terms = _terms(select)
        _need(1 <= len(terms) <= 16 and (not names or len(names) == len(terms)))
        output, aliases = {}, set()
        for i, term in enumerate(terms):
            expr = term.child_by_field_name("value")
            alias = _alias(term, expr)
            if condition is not None and alias:
                _need(alias != _identifier(condition.child_by_field_name("name")))
            label = alias
            if not label and expr.type == "field":
                label = _identifier(expr.child_by_field_name("name"))
            if label:
                _need(label not in aliases)
                aliases.add(label)
            key = _identifier(names[i]) if names else alias
            _need(outer or key is not None)
            value = self._expr(expr, qualifier, row)
            if self.target == term or len(terms) == 1 and self.target in {select, block}:
                self.result = value
            if key:
                _need(key not in output)
                proof = {Step(self.file, term, "sql-column")}
                if names:
                    proof.add(Step(self.file, names[i], "sql-column"))
                output[key] = value.via(proof)
        if condition is not None:
            # Do not use SELECT-list aliases or coerce numbers and strings.
            value = self._expr(condition, qualifier, row)
            _need(value.kind == "boolean")
        return output


def describe(file: str, node: Node, unit) -> Datum | None:
    """Resolve a projection or boolean filter input through a closed statement."""
    root = unit if isinstance(unit, Node) else getattr(unit, "node", None)
    if not isinstance(node, Node) or not isinstance(root, Node) or root.type != "program" or root.has_error:
        return None
    if node == root:
        if root.named_child_count != 1:
            return None
        node = root.named_child(0)
    if node.type == "identifier" and node.parent and node.parent.type == "field":
        if node == node.parent.child_by_field_name("name"):
            node = node.parent
    statement = node
    for _ in range(64):
        if statement.parent == root:
            break
        if statement.parent is None:
            return None
        statement = statement.parent
    else:
        return None
    if (statement.type != "statement" or statement.descendant_count > 1024
            or statement.end_byte - statement.start_byte > 16_384):
        return None
    scan = _Projection(file, node)
    try:
        scan.query(statement, {}, outer=True)
    except ValueError:
        return None
    # Plain scalar expressions retain their original independent evaluator.
    return scan.result if scan.result and scan.result.steps else None
