"""Nonempty Go slice views. Read and write the backing cells, expose only visible spans."""
from .alias_state import State, bits
from .object_sharing import _bounded, _need, snapshot
from .predicates import parts
from .structure import position


def lower(frame, node, depth):
    _need(frame.lang == "go" and sum(p.type == ":" for p in parts(node)) == 1,
          "expected an ordinary two-index slice")

    def optional(key):
        expr = node.child_by_field_name(key)
        return frame.term(expr, depth+1) if expr else None

    return dict(op="view", at=position(node), base=frame.term(node.child_by_field_name("operand"), depth+1),
                start=optional("start"), end=optional("end"))


def _id(bit):
    return bit.bit_length()-4


def span(vm, bit):
    owner, start = vm.views.get(bit, (bit, 0))
    return owner, start, start+vm.sizes[bit]


def evaluate(frame, op, depth):
    vm, at = frame.vm, op["at"]
    _need(vm.lang == "go")
    base = frame.term(op["base"], depth+1)
    _need(base in vm.sizes, "expected a closed slice")
    low = frame.ordinal(op["start"], depth) if op["start"] is not None else 0
    high = frame.ordinal(op["end"], depth) if op["end"] is not None else vm.sizes[base]
    # We deliberately make no assumptions about capacity outside the current length.
    _need(0 <= low < high <= vm.sizes[base], "expected a nonempty in-length sub-slice")
    owner, offset, _ = span(vm, base)
    start, size = offset + low, high-low
    for handle in vm.sizes:
        if span(vm, handle) == (owner, start, start+size):
            return handle
    _bounded(len(vm.records) < 64)
    handle = 1 << (len(vm.records)+3)
    vm.records.append(dict(kind="view", frame=frame.number, line=at["line"], byteOffset=at["byteOffset"],
                           backing=_id(owner), offset=start, length=size))
    vm.views[handle] = (owner, start)
    vm.sizes[handle] = size
    return handle


def visible(vm):
    if not vm.views:
        return vm.heap
    # Project the current backing contents on demand. Never copy values at view creation.
    heap = State([], fields=vm.heap.fields.copy())
    for handle, (owner, start) in vm.views.items():
        for i in range(vm.sizes[handle]):
            heap.put(handle, str(i), vm.heap.get(owner, str(start+i)), 0, 0)
    return heap


def protected_cells(vm, group):
    return {vm.cell(bit, i) for bit in bits(group) for i in range(vm.sizes[bit])}


def describe(vm, left, right):
    heap = visible(vm)
    graph = snapshot(heap, left, right, vm.sizes, vm.records)
    a, b = heap.reachable(left), heap.reachable(right)
    ids = {bit:i for i,bit in enumerate(bits(a | b))}
    stores = {}
    for handle, i in ids.items():
        owner, lo, hi = span(vm, handle)
        if owner not in stores:
            stores[owner] = len(stores)
        graph["objects"][i].update(backing=stores[owner], start=lo, end=hi)
    graph["backingStores"] = [vm.records[_id(owner)] for owner in stores]
    overlaps = []
    for x in bits(a):
        owner, lo, hi = span(vm, x)
        for y in bits(b):
            other, lower, upper = span(vm, y)
            start, end = max(lo, lower), min(hi, upper)
            if x != y and owner == other and start < end:
                _bounded(len(overlaps) < 128)
                overlaps.append(dict(left=ids[x], right=ids[y], backing=stores[owner], start=start, end=end))
                if x == left and y == right:
                    graph["relation"] = "overlap"
    if overlaps and graph["relation"] == "separate":
        graph["relation"] = "nested"
    graph["overlaps"] = overlaps
    return graph


def copy_into(frame, op, depth):
    from .sharing_program import Ordinal
    vm = frame.vm
    _need(op["method"] == "copy" and type(op["arguments"]) is list and len(op["arguments"]) == 1)
    dest = frame.term(op["base"], depth+1)
    src = frame.term(op["arguments"][0], depth+1)
    _need(dest in vm.sizes and src in vm.sizes)
    # A forward loop over the live store would overwrite unread source cells
    # whenever the destination overlaps a later part of the source range.
    values = vm.elements(src)[:vm.sizes[dest]]
    for i, value in enumerate(values):
        owner, key = vm.cell(dest, i)
        if vm.watch:
            vm.watch.put(frame, op["at"], owner, key, "copy")
        vm.put(owner, key, value)
    return Ordinal(len(values), frozenset())
