"""Ordinary shallow copies and end updates of closed arrays."""
from .direct_calls import arguments
from .model import children
from .name_checks import _ECMA
from .object_sharing import _bounded, _need
from .predicates import parts
from .structure import position


def _method(node, lang):
    if lang == "java":
        obj, key = (node.child_by_field_name(k) for k in ("object", "name"))
        if obj and key and key.text == b"clone":
            _need(children(node) == [obj, key, node.child_by_field_name("arguments")])
            return obj, "copy"
    elif lang == "python" or lang in _ECMA:
        fn = node.child_by_field_name("function")
        if fn and fn.type == ("attribute" if lang == "python" else "member_expression"):
            key = fn.child_by_field_name("attribute" if lang == "python" else "property")
            expected = ((b"copy", b"append", b"extend", b"pop") if lang == "python" else
                        (b"slice", b"concat", b"push", b"pop"))
            if key and key.text in expected:
                return fn.child_by_field_name("object"), key.text.decode()
    return None


def method(frame, node, depth):
    target = _method(node, frame.lang)
    if not target:
        return None
    base, kind = target
    args = arguments(node, frame.lang)
    _need(base and len(args) <= 8)
    if kind in ("append", "extend", "push", "pop"):
        return dict(op="mutate", method=kind, at=position(node), base=frame.term(base, depth+1),
                    arguments=[frame.term(x, depth+1) for x in args])
    _need(not args or kind == "slice" and len(args) <= 2 or kind == "concat")
    obj = frame.term(base, depth+1)
    values = [frame.term(x, depth+1) for x in args]
    if kind == "concat":
        return dict(op="concat", at=position(node), arrays=[obj, *values])
    return dict(op="copy", at=position(node), base=obj, dictionaryCopy=kind == "copy" and frame.lang == "python",
                start=values[0] if values else None, end=values[1] if len(values) == 2 else None)


def slice_copy(frame, node, depth):
    item = node.child_by_field_name("subscript")
    if frame.lang != "python" or not item or item.type != "slice":
        return None
    _need(len(children(node)) == 2 and all(c.type != "," for c in parts(node)))
    fields = [[]]
    for part in parts(item):
        if part.type == ":":
            fields.append([])
        else:
            fields[-1].append(part)
    _need(len(fields) in (2, 3) and all(len(f) <= 1 for f in fields))
    if len(fields) == 3:
        _need(not fields[2] or fields[2][0].text == b"1", "expected a unit slice step")
    begin, end = [frame.term(f[0], depth+1) if f else None for f in fields[:2]]
    base = frame.term(node.child_by_field_name("value"), depth+1)
    return dict(op="copy", at=position(node), base=base, start=begin, end=end)


def spread(frame, node, depth):
    if node.type not in ("list", "array"):
        return None
    spread_type = "list_splat" if frame.lang == "python" else "spread_element"
    if not any(c.type == spread_type for c in children(node)):
        return None
    _bounded(node.child_count <= 194)
    items, expect_value = [], True
    for c in parts(node)[1:-1]:
        if c.type == ",":
            _need(not expect_value, "array elision")
            expect_value = True
            continue
        _need(c.is_named and expect_value)
        if c.type == spread_type:
            args = children(c)
            _need(len(args) == 1)
            items.append(dict(expand=True, term=frame.term(args[0], depth+1)))
        else:
            items.append(dict(expand=False, term=frame.term(c, depth+1)))
        expect_value = False
    _bounded(len(items) <= 64)
    return dict(op="spread", at=position(node), items=items)


def evaluate(frame, op, depth):
    vm, kind = frame.vm, op["op"]

    def value(term):
        return frame.term(term, depth+1)

    def bound(term, default):
        return frame.ordinal(term, depth) if term is not None else default

    if kind == "copy":
        _need(vm.lang in {"java", "python"} | _ECMA)
        owner = value(op["base"])
        _need(owner in vm.sizes)
        if owner in vm.fields:
            from .sharing_fields import allocate, members
            _need(vm.lang == "python" and op.get("dictionaryCopy") is True
                  and op["start"] is None and op["end"] is None)
            return allocate(frame, op["at"], members(vm, owner))
        if vm.lang == "java":
            _need(op["start"] is None and op["end"] is None)
        lo = bound(op["start"], 0)
        hi = bound(op["end"], vm.sizes[owner])
        items = vm.elements(owner)[lo:hi]
    elif kind == "concat":
        _need(vm.lang in _ECMA and type(op["arrays"]) is list and 1 <= len(op["arrays"]) <= 9)
        # Array.concat resolves every argument before reading any elements.
        arrays = [value(arg) for arg in op["arrays"]]
        items = [x for owner in arrays for x in vm.elements(owner)]
    else:
        _need(kind == "spread" and (vm.lang in _ECMA or vm.lang == "python"))
        _need(type(op["items"]) is list and len(op["items"]) <= 64)
        items = []
        for item in op["items"]:
            _need(type(item["expand"]) is bool)
            result = value(item["term"])
            # Spread enumerates each operand before the next expression.
            items.extend(vm.elements(result) if item["expand"] else [result])
            _bounded(len(items) <= 64)
    return frame.allocate(items, op["at"])


def mutate(frame, op, depth, *, used):
    from .sharing_program import Ordinal
    vm, kind = frame.vm, op["method"]
    if vm.lang == "go":
        from .sharing_views import copy_into
        return copy_into(frame, op, depth)
    valid = ("append", "extend", "pop") if vm.lang == "python" else ("push", "pop")
    _need((vm.lang == "python" or vm.lang in _ECMA) and kind in valid
          and type(op["arguments"]) is list and len(op["arguments"]) <= 8)
    owner = frame.term(op["base"], depth+1)
    _need(owner in vm.sizes and owner not in vm.fields, "expected a local array receiver")
    args = [frame.term(x, depth+1) for x in op["arguments"]]
    size = vm.sizes[owner]
    if kind == "pop":
        _need(not args and size, "expected a final element")
        key = str(size-1)
        value = vm.ordinals.pop((owner, key), vm.heap.get(owner, key))
        del vm.heap.fields[owner, key]
        vm.sizes[owner] = size-1
        if vm.watch:
            vm.watch.put(frame, op["at"], owner, key, kind)
        return value
    if kind == "push":
        _need(args, "expected explicit new elements")
    else:
        _need(len(args) == 1 and not used, "expected a standalone list update")
        if kind == "extend":
            # Materialize the original positions first, including self-extension.
            args = vm.elements(args[0])
    _bounded(size + len(args) <= 64)
    vm.sizes[owner] += len(args)
    for i, value in enumerate(args, size):
        vm.put(owner, str(i), value)
        if vm.watch:
            vm.watch.put(frame, op["at"], owner, str(i), kind)
    if used:
        return Ordinal(vm.sizes[owner], frozenset())
