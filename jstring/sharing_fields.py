"""Closed Python dictionaries and ECMAScript own data properties in the array heap."""
import re

from .model import children
from .name_checks import _ECMA
from .object_sharing import _bounded, _need
from .structure import position


def _key(frame, node):
    _need(node and node.end_byte - node.start_byte <= 130)
    name = node.text
    if node.type == "string":
        _need(name[:1] in (b"'", b'"') and name[-1:] == name[:1])
        name = name[1:-1]
    else:
        _need(node.type in ("property_identifier", "shorthand_property_identifier") and frame.lang in _ECMA)
    _need(re.fullmatch(rb"[A-Za-z_$][A-Za-z0-9_$]{0,127}", name), "expected a plain field key")
    if frame.lang in _ECMA:
        _need(name not in (b"__proto__", b"prototype", b"constructor", b"length"),
              "unsupported prototype or length property")
    labels = frame.program.labels
    tag = labels.setdefault(name, len(labels))
    _bounded(tag < 128)
    return tag


def access(frame, node, depth):
    if node.type == "member_expression":
        _need(frame.lang in _ECMA and not node.child_by_field_name("optional_chain"))
        key = node.child_by_field_name("property")
        if key and key.text == b"length":
            return None
        obj = node.child_by_field_name("object")
    elif node.type in ("subscript_expression", "subscript"):
        _need(not node.child_by_field_name("optional_chain"))
        key = node.child_by_field_name("subscript" if frame.lang == "python" else "index")
        if not key or key.type != "string":
            return None
        if frame.lang in _ECMA and key.text[1:-1].isdigit():
            return None
        _need(not any(c.type == "," for c in node.children))
        obj = node.child_by_field_name("value" if frame.lang == "python" else "object")
    else:
        return None
    _need(obj and len(children(node)) == 2)
    return dict(base=frame.term(obj, depth+1), field=_key(frame, key))


def literal(frame, node, depth):
    _need((node.type == "object" and frame.lang in _ECMA)
          or (node.type == "dictionary" and frame.lang == "python"))
    items = []
    for pair in children(node):
        _bounded(len(items) < 64)
        if pair.type in ("spread_element", "dictionary_splat"):
            args = children(pair)
            _need(len(args) == 1)
            items.append(dict(spread=frame.term(args[0], depth+1)))
        elif pair.type == "pair":
            key, value = (pair.child_by_field_name(k) for k in ("key", "value"))
            _need(key and value and children(pair) == [key, value])
            items.append(dict(field=_key(frame, key), value=frame.term(value, depth+1)))
        elif pair.type == "shorthand_property_identifier":
            items.append(dict(field=_key(frame, pair),
                              value=dict(op="load", at=position(pair), slot=frame.slot(pair))))
        else:
            _need(False, "expected ordinary data properties")
    return dict(op="record", at=position(node), entries=items)


def allocate(frame, at, fields):
    _bounded(len(fields) <= 64)
    handle = frame.allocate(list(fields.values()), at)
    frame.vm.fields[handle] = tuple(fields)
    frame.vm.records[handle.bit_length()-4]["fields"] = list(fields)
    return handle


def members(vm, owner):
    _need(owner in vm.fields, "expected a closed record")
    return {field:vm.read(owner, str(i)) for i,field in enumerate(vm.fields[owner])}


def evaluate(frame, op, depth):
    vm = frame.vm
    _need((vm.lang in _ECMA or vm.lang == "python") and type(op["entries"]) is list)
    _bounded(len(op["entries"]) <= 64)
    data = {}
    for entry in op["entries"]:
        if "spread" in entry:
            _need(set(entry) == {"spread"})
            owner = frame.term(entry["spread"], depth+1)
            data.update(members(vm, owner))
        else:
            key = entry["field"]
            _need(type(key) is int and 0 <= key < 128)
            data[key] = frame.term(entry["value"], depth+1)
        _bounded(len(data) <= 64)
    return allocate(frame, op["at"], data)


def destination(vm, owner, key):
    if key not in vm.fields[owner]:
        _bounded(vm.sizes[owner] < 64)
        vm.fields[owner] += (key,)
        vm.records[owner.bit_length()-4]["fields"].append(key)
        vm.sizes[owner] += 1
    return owner, str(vm.fields[owner].index(key))
