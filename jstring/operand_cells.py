"""Recover the last value of a local, fixed-index element at the time of its read.

Replay only the bounded prefix ending at the demanded access. A stored
source expression is evaluated at its own site by the normal component graph.
"""
from dataclasses import dataclass, field, replace

from .argument_sources import _CALL, _at
from .decision_errors import Exhausted, Unsupported
from .guards import _strip
from .model import children
from .scalar import _JS

_ACCESS = {"array_access", "subscript_expression", "subscript", "index_expression"}
_ALLOC = {"array_creation_expression", "array_initializer", "list", "array",
          "array_expression", "composite_literal", "initializer_list"}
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
    if (node.type not in ("integer", "number", "decimal_integer_literal", "int_literal",
                          "integer_literal", "number_literal") or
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
    by_value: bool = False


def _literal(node, lang):
    body = node
    by_value = False
    length = None
    if lang == "go":
        hint = node.child_by_field_name("type")
        body = node.child_by_field_name("body")
        _need(node.type == "composite_literal" and hint and body and hint.type in {"array_type", "slice_type"})
        element = hint.child_by_field_name("element")
        _need(element and element.text in (b"int", b"bool", b"string"))
        if hint.type == "array_type":
            length = hint.child_by_field_name("length")
            _need(length)
            by_value = True
    elif lang == "rust":
        _need(node.type == "array_expression" and not any(c.type == ";" for c in node.children))
        by_value = True
    elif lang in {"c", "cpp"}:
        _need(node.type == "initializer_list")
        decl = node.parent.child_by_field_name("declarator")
        _need(decl and decl.type == "array_declarator")
        length = decl.child_by_field_name("size")
        _need(length)
    elif lang == "java":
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
    if lang == "go":
        _need(all(i.type == "literal_element" and len(children(i)) == 1 for i in items))
        items = [children(i)[0] for i in items]
    if lang in {"c", "cpp"}:
        _need(not any(i.type in {"initializer_pair", "initializer_list"} for i in items))
    size = _number(length) if length else len(items)
    _need(size is not None and len(items) <= size)
    result = _Array(node, size, length, by_value=by_value)
    result.cells = {i: (v, v) for i, v in enumerate(items)}
    return result


class _Prefix:
    reads = _ACCESS | {"field_access"}
    stores = _ACCESS
    allocations = _ALLOC

    def __init__(self, query):
        self.query = query
        self.ir = query.unit.ir
        self.lang = query.unit.lang
        self.bindings = self.ir.bindings
        self.objects = {}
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
            if node.type == "identifier" and node != focus and self.bindings.declaration(node) in self.objects:
                parent = node.parent
                _need(parent and (parent.type in self.reads or parent == getattr(self, "getter", None))
                      and children(parent)[0] == node, "storage reference may escape")
            if node.child_count > 256:
                raise Exhausted("indexed expression size limit exceeded")
            todo.extend(children(node))

    def access(self, node):
        items = children(node)
        _need(len(items) == 2 and items[0].type == "identifier")
        slot = self.bindings.declaration(items[0])
        _need(slot in self.objects, "unknown indexed receiver")
        array, via = self.objects[slot]
        if node.type == "field_access":
            _need(self.lang == "java" and items[1].text == b"length" and array.bound)
            return array, via, None
        _need(node.type in _ACCESS and not any(c.type in {",", "optional_chain", "?."} for c in node.children))
        key = items[1]
        if self.lang == "cpp" and key.type == "subscript_argument_list":
            _need(len(children(key)) == 1 and not any(c.type == "," for c in key.children))
            key = children(key)[0]
        index = _number(_strip(key))
        _need(index is not None and array.length is not None and index < array.length,
              "unverified or out-of-range element index")
        return array, via, index

    def reserve(self):
        self.created += 1
        if self.created > 16:
            raise Exhausted("indexed allocation limit exceeded")

    def store(self, ins):
        a = ins.action
        _need(a.kind == "store" and not a.compound and not ins.conditional and a.value is not None
              and a.target.type in self.stores)
        obj, _, key = self.access(a.target)
        self.check(a.value)
        return obj, key, (a.value, a.target)

    def update(self, ins):
        a = ins.action
        _need(not a.compound and not ins.conditional and a.value is not None)
        value = _strip(a.value)
        if a.kind == "expr" and value.type in _CALL and hasattr(self.query, "writers"):
            from .operand_effects import apply
            apply(self, value)
            return
        if a.kind == "store":
            array, index, item = self.store(ins)
            if index not in array.cells and len(array.cells) >= 64:
                raise Exhausted("indexed write limit exceeded")
            array.cells[index] = item
            return
        _need(a.kind == "bind" and ins.slot is not None and a.target.type == "identifier")
        if self.lang in _JS and ins.slot != a.target and ins.slot.parent.type == "variable_declarator":
            decl = ins.slot.parent.parent
            token = decl.child_by_field_name("kind")
            _need(not token or token.type != "const")
        if value.type == "identifier" and self.bindings.declaration(value) in self.objects:
            original, _ = self.objects[self.bindings.declaration(value)]
            self.copy_slot(ins.slot, original)
            if original.by_value:
                self.reserve()
                # The element expressions and their write sites are immutable.
                # Subsequent writes to either array replace only its own entries.
                original = replace(original, cells=original.cells.copy())
            self.objects[ins.slot] = original, a.target
        else:
            if value.type in self.allocations:
                self.reserve()
                self.objects[ins.slot] = self.initialize(value), a.target
            else:
                self.check(value)
                self.objects.pop(ins.slot, None)

    def copy_slot(self, slot, original):
        _need(self.lang not in {"c", "cpp"}, "possible pointer conversion")

    def initialize(self, value):
        self.check(value)
        return _literal(value, self.lang)

    def sources(self, item, row):
        if hasattr(self.query, "writers"):
            from .operand_effects import record
            record(self, (item,) if isinstance(item, tuple) else item.values, row)
        if isinstance(item, tuple):
            return [item]
        row["valueCount"] = len(item.values)
        if item.write_on_true:
            row["writeOnTrue"] = list(item.write_on_true)
        return [*item.values, *((test, None) for test in item.conditions)]

    def read(self, node, row, array, index):
        if index is None:
            return "array-length", [(array.bound, None)]
        row["index"] = index
        if index in array.cells:
            return "element", self.sources(array.cells[index], row)
        _need(array.bound is not None and array.length is not None)
        return "default-element", [(array.bound, None)]

    def before(self, node):
        block = 0
        seen = set()
        while block not in seen:
            seen.add(block)
            self.query.spend()
            code = self.ir.code[block]
            if (len(code) == 1 and code[0].action.kind == "test" and code[0].action.value
                    and not _contains(code[0].region, node) and hasattr(self.query, "controls")):
                from .operand_joins import join
                block = join(self, block, code[0].action.value)
                continue
            for ins in code:
                if _contains(ins.region, node):
                    value = ins.action.value
                    _need(value and _contains(value, node))
                    self.check(value, node)
                    return
                self.update(ins)
            edges = self.ir.succ[block]
            _need(len(edges) == 1 and edges[0][1] == "next", "nonlinear indexed prefix")
            block = edges[0][0]
        raise Unsupported("cyclic indexed prefix")

    def lookup(self, node, row):
        self.before(node)
        array, via, index = self.access(node)
        point = self.query.file
        row.update(allocation=_at(point, array.site), receiver=_at(point, via))
        return self.read(node, row, array, index)


def resolve(query, node, row):
    if node.type not in _ACCESS | {"field_access"}:
        return None
    _need(query.unit.lang in _JS | {"java", "python", "go", "c", "cpp", "rust"})
    return _Prefix(query).lookup(node, row)
