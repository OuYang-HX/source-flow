"""Carry the requested component through a direct caller edge.

The synthetic argument distinguishes two field requests on one actual.
Keys never enter the shared snapshot or any emitted result.
"""
from dataclasses import dataclass

from .argument_sources import _at
from .guards import _strip
from .model import children
from .operand_cells import _ACCESS, _Prefix, _need, _number
from .operand_fields import _Fields, component


@dataclass(frozen=True, slots=True)
class _Actual:
    node: object
    origin: int
    type = "projected-actual"

    @property
    def start_point(self):
        return self.node.start_point

    @property
    def start_byte(self):
        return self.node.start_byte

    @property
    def end_byte(self):
        return self.node.end_byte


def _component(q, node, row):
    parts = children(node)
    _need(len(parts) == 2, "ambiguous parameter component")
    if q.storage == "fields":
        pair = component(node, q.unit.lang)
        _need(pair and pair[1] is not None and pair[0] == parts[0], "unknown parameter field")
        row["member"] = _at(q.file, parts[1])
        return pair[1]
    if node.type == "field_access":
        _need(q.unit.lang == "java" and parts[1].text == b"length")
        row["length"] = True
        return None
    _need(node.type in _ACCESS and not any(c.type in {",", "optional_chain", "?."} for c in node.children))
    index = _number(_strip(parts[1]))
    _need(index is not None, "unknown parameter index")
    row["elementIndex"] = index
    return index


def parameter(q, node, row):
    prefix = _Fields if q.storage == "fields" else _Prefix
    if isinstance(node, _Actual):
        receiver = node.node
    elif node.type in prefix.reads and node.named_child_count <= 16:
        parts = children(node)
        if len(parts) != 2 or parts[0].type != "identifier":
            return False
        receiver = parts[0]
    else:
        return False
    bindings = q.unit.ir.bindings
    slot = bindings.declaration(receiver)
    if slot not in q.formals:
        return False
    records = getattr(bindings, "records", None)
    _need((records or q.unit.lang not in {"c", "cpp"}) and bindings.unchanged_parameter(receiver),
          "unverified storage parameter")
    _need((q.file, q.unit.node) != q.boundary, "storage parameter is open at the entry")
    # The receiver must still have the contents it had at call entry.
    # No stores to an unknown receiver or earlier escapes are admitted.
    prefix(q).before(node.node if isinstance(node, _Actual) else node)
    if isinstance(node, _Actual):
        origin = node.origin
    else:
        origin = row["id"]
        key = _component(q, node, row)
        q.projections[origin] = (records.declared(slot), key) if records else key
    if records:
        layout, key = q.projections[origin]
        _need(layout and records.declared(slot) == layout and key in layout.names, "unverified field transfer")
    row.update(kind="parameter", index=q.formals.index(slot), formal=_at(q.file, slot),
               component=origin)
    return True


def actuals(q, arguments, formals):
    result = []
    for node, row in zip(arguments, formals, strict=True):
        if "component" in row:
            _need(node.type == "identifier", "expected a single local storage name at the call")
            node = _Actual(node, row["component"])
        result.append(node)
    return tuple(result)


def lookup(q, node, row):
    prefix = (_Fields if q.storage == "fields" else _Prefix)(q)
    actual = node.node
    prefix.before(actual)
    slot = prefix.bindings.declaration(actual)
    _need(slot in prefix.objects, "no verified allocation for the passed object")
    record, via = prefix.objects[slot]
    row.update(component=node.origin, allocation=_at(q.file, record.site), receiver=_at(q.file, via))
    if hasattr(prefix, "links") and prefix.links.aliases.get(slot):
        row["receiverLinks"] = prefix.links.capture(prefix.links.aliases[slot])
    key = q.projections[node.origin]
    if q.storage == "fields":
        if prefix.records:
            layout, key = key
            _need(layout == record.layout, "inconsistent field transfer")
        prefix.verify(record, key)
        _need(key in record.cells, "unknown passed field")
        if prefix.records:
            prefix.records.evidence(record, key, row)
        return "field", prefix.sources(record.cells[key], row)
    if key is None:
        _need(q.unit.lang == "java" and record.bound, "no verified array length")
    else:
        _need(record.length is not None and key < record.length, "unverified passed array index")
    return prefix.read(actual, row, record, key)
