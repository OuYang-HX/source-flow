"""Recover the last value of a local, fixed-index element at the time of its read.

Replay only the straight-line prefix ending at the demanded access. A stored
source expression is evaluated at its own site by the normal component graph.
"""
from dataclasses import dataclass, field

from .argument_sources import _CALL, _at
from .decision_errors import Exhausted, Unsupported
from .guards import _strip
from .model import children
from .scalar import _JS

_ACCESS = {"array_access", "subscript_expression", "subscript"}
_ALLOC = {"array_creation_expression", "array_initializer", "list", "array"}
_EXCLUDE = {"update_expression", "assignment_expression", "named_expression", "augmented_assignment",
            "spread_element", "list_splat", "await", "await_expression", "yield", "new_expression",
            "object_creation_expression", "lambda", "lambda_expression", "arrow_function",
            "function_expression", "delete_statement", "field_assignment", "augmented_assignment_expression"}
_SHAPE = "expected a fixed local array or list without escape"


def _need(ok, msg=_SHAPE):
    if not ok:
        raise Unsupported(msg)


def _contains(a, b):
    return a.start_byte <= b.start_byte and b.end_byte <= a.end_byte


def _number(node):
    if (node.type not in ("integer", "number", "decimal_integer_literal") or
            node.end_byte - node.start_byte > 6 or not node.text.isdigit()):
        return None
    raw = node.text
    return int(raw) if len(raw) == 1 or raw[:1] != b"0" else None


@dataclass
class _Array:
    site: object
    length: int | None
    bound: object = None
    cells: dict = field(default_factory=dict)


def _literal(node, lang):
    body = node
    if lang == "java":
        if node.type == "array_creation_expression":
            element = node.child_by_field_name("type")
            dims = node.children_by_field_name("dimensions")
            _need(element and element.text in (b"int", b"boolean", b"String") and len(dims) == 1)
            body = node.child_by_field_name("value")
            if body is None:
                size = children(dims[0])
                _need(dims[0].type == "dimensions_expr" and len(size) == 1)
                return _Array(node, _number(size[0]), size[0])
            _need(sum(p.type == "[" for p in dims[0].children) == 1)
        _need(body.type == "array_initializer")
    else:
        _need(node.type == ("list" if lang == "python" else "array"))
    items = children(body)
    if len(items) > 64:
        raise Exhausted("indexed initializer limit exceeded")
    # JavaScript holes are different from explicit values. A trailing
    # comma is harmless. No flattening of spreads or nested storage.
    commas = [i for i, c in enumerate(body.children) if c.type == ","]
    _need(len(commas) == max(0, len(items)-1) or
          items and len(commas) == len(items) and body.child(commas[-1]).start_byte >= items[-1].end_byte)
    result = _Array(node, len(items))
    result.cells = {i: (v, v) for i, v in enumerate(items)}
    return result


class _Prefix:
    def __init__(self, query):
        self.query = query
        self.ir = query.unit.ir
        self.lang = query.unit.lang
        self.bindings = self.ir.bindings
        self.arrays = {}
        self.created = 0

    def check(self, expr, focus=None):
        """No calls, hidden writes or unsupported transfers before a read."""
        todo = [expr]
        while todo:
            node = todo.pop()
            self.query.spend()
            _need(node.type not in _EXCLUDE)
            if node.type == "unary_expression":
                _need(node.child_count and node.child(0).type != "delete")
            if node.type in _CALL:
                _need(focus is not None and _contains(node, focus), "unverified call before indexed read")
            if node.type == "identifier" and self.bindings.declaration(node) in self.arrays:
                parent = node.parent
                _need(parent and parent.type in _ACCESS | {"field_access"}
                      and children(parent)[0] == node, "array reference may escape")
            if node.child_count > 256:
                raise Exhausted("indexed expression size limit exceeded")
            todo.extend(children(node))

    def access(self, node):
        items = children(node)
        _need(len(items) == 2 and items[0].type == "identifier")
        slot = self.bindings.declaration(items[0])
        _need(slot in self.arrays, "unknown indexed receiver")
        array, via = self.arrays[slot]
        if node.type == "field_access":
            _need(self.lang == "java" and items[1].text == b"length" and array.bound)
            return array, via, None
        _need(node.type in _ACCESS and not any(c.type in {",", "optional_chain", "?."} for c in node.children))
        index = _number(_strip(items[1]))
        _need(index is not None and array.length is not None and index < array.length,
              "unverified or out-of-range element index")
        return array, via, index

    def update(self, ins):
        a = ins.action
        _need(not a.compound and not ins.conditional and a.value is not None)
        value = _strip(a.value)
        if a.kind == "store":
            _need(a.target.type in _ACCESS)
            array, _, index = self.access(a.target)
            self.check(value)
            if index not in array.cells and len(array.cells) >= 64:
                raise Exhausted("indexed write limit exceeded")
            array.cells[index] = a.value, a.target
            return
        _need(a.kind == "bind" and ins.slot is not None and a.target.type == "identifier")
        if self.lang in _JS and ins.slot != a.target and ins.slot.parent.type == "variable_declarator":
            decl = ins.slot.parent.parent
            token = decl.child_by_field_name("kind")
            _need(not token or token.type != "const")
        if value.type == "identifier" and self.bindings.declaration(value) in self.arrays:
            original, _ = self.arrays[self.bindings.declaration(value)]
            self.arrays[ins.slot] = original, a.target
        else:
            self.check(value)
            if value.type in _ALLOC:
                self.created += 1
                if self.created > 16:
                    raise Exhausted("indexed allocation limit exceeded")
                self.arrays[ins.slot] = _literal(value, self.lang), a.target
            else:
                self.arrays.pop(ins.slot, None)

    def lookup(self, node, row):
        block = 0
        seen = set()
        while block not in seen:
            seen.add(block)
            self.query.spend()
            for ins in self.ir.code[block]:
                if _contains(ins.region, node):
                    value = ins.action.value
                    _need(value and _contains(value, node))
                    self.check(value, node)
                    array, via, index = self.access(node)
                    point = self.query.file
                    row.update(allocation=_at(point, array.site), receiver=_at(point, via))
                    if index is None:
                        return "array-length", [(array.bound, None)]
                    row["index"] = index
                    if index in array.cells:
                        return "element", [array.cells[index]]
                    _need(array.bound is not None and array.length is not None)
                    return "default-element", [(array.bound, None)]
                self.update(ins)
            edges = self.ir.succ[block]
            _need(len(edges) == 1 and edges[0][1] == "next", "nonlinear indexed prefix")
            block = edges[0][0]
        raise Unsupported("cyclic indexed prefix")


def resolve(query, node, row):
    if node.type not in _ACCESS | {"field_access"}:
        return None
    _need(query.unit.lang in _JS | {"java", "python"})
    return _Prefix(query).lookup(node, row)
