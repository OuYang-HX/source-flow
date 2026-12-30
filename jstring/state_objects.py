"""Local allocation identities, fixed field writes and closed container operations.

Shape keys never leave this module as output. Any unrecognized mutation or escape
forgets heap contents, including those reached through aliases.
"""
from __future__ import annotations

from dataclasses import replace

from . import object_syntax as syntax
from .domain import UNKNOWN, Address, Step, evidence, literal, reference
from .predicates import converted
from .scalar import _JS
from .state_memory import MAX_KEYS, Shape

_INDEX = {"subscript", "array_access", "subscript_expression", "index_expression"}
_METHODS = {"push", "pop", "append", "get", "set", "put", "add", "size", "clear"}


def _index(node):
    return (node.child_by_field_name("subscript") or node.child_by_field_name("index"))


def _key(value, lang):
    if value.exact:
        item = value.values[0]
        if type(item) is int and item >= 0:
            return str(item)
        if type(item) is str and len(item) <= 256:
            return item if lang in _JS else "s:" + item
    return None


def _shape(node, lang, owner, file):
    if lang in _JS:
        return ("list" if node.type == "array" else "record"), None
    if lang == "python":
        return ("list" if node.type == "list" else "map"), None
    if lang == "go":
        if node.type == "unary_expression":
            return "record", None
        hint = node.child_by_field_name("type")
        return ("list" if hint and hint.type == "slice_type" else "map"), None
    if lang == "java" and node.type == "object_creation_expression":
        typ = node.child_by_field_name("type")
        if typ and typ.end_byte - typ.start_byte <= 512 and any(
                name in typ.text for name in (b"ArrayList", b"HashMap")):
            return owner.names.java_collection(file, node) or "record", None
        return "record", None
    parent = node.parent if node.type == "array_initializer" else node
    if parent and parent.type == "variable_declarator":
        parent = parent.parent
    hint = parent.child_by_field_name("type") if parent else None
    element = owner.java_elements.get(hint.text.removesuffix(b"[]")) if hint else None
    return "array", element or "unknown"


def _method(node, lang):
    if lang == "java":
        name = node.child_by_field_name("name")
    else:
        fn = node.child_by_field_name("function")
        if not fn or fn.type not in {"member_expression", "attribute"}:
            return None
        name = fn.child_by_field_name("property") or fn.child_by_field_name("attribute")
    if name and name.end_byte - name.start_byte <= 12:
        word = name.text.decode()
        if word in _METHODS:
            return word
    return None


class Objects:
    """Methods used by the expression interpreter; the frame is private to a block."""

    def allocate(self, node):
        entries = syntax.members(node, self.lang)
        if entries is None or self.repeated or len(entries) > MAX_KEYS:
            return self.opaque(node, "unmodeled-allocation")
        kind, element = _shape(node, self.lang, self.flow.owner, self.file)
        address = Address(self.file, node, self.flow.context)
        steps = frozenset({Step(self.file, node, "allocation")})
        data = {}
        for key, expr in entries:
            item = self.walk(expr)
            data[key] = converted(item, element) if element else item
        length = len(data) if kind in {"list", "array", "map"} else None
        if kind == "array" and node.type == "array_creation_expression" and not node.child_by_field_name("value"):
            dims = [x for x in node.named_children if x.type == "dimensions_expr"]
            size = self.walk(dims[0].named_child(0)) if dims else UNKNOWN
            length = size.values[0] if size.exact and size.kind == "integer" and size.values[0] >= 0 else None
            steps = evidence(steps, size.steps)
        self.frame.allocate(address, Shape(kind, data, length, steps, element))
        return reference(address, steps)

    def location(self, node, access):
        base, key = access
        owner = self.walk(base)
        shape = self.frame.heap.get(owner.ref)
        if (self.lang == "java" and node.type == "field_access" and shape
                and shape.kind in {"record", "parameter"} and key is not None):
            key = self.flow.owner.fields.slot(self.flow, node, key)
        if node.type in _INDEX:
            index = _index(node)
            if index is not None:
                item = self.walk(index)
                owner = owner.via(item.steps)
                if (key is None and not node.child_by_field_name("optional_chain")
                        and node.child_count <= 16 and not any(c.type == "," for c in node.children)):
                    key = _key(item, self.lang)
        if shape and shape.kind in {"array", "list"} and key is not None:
            if key == "length" and self.lang in _JS | {"java"}:
                pass
            elif not key.isascii() or not key.isdecimal() or len(key) > 9 or str(int(key)) != key:
                key = None
        if self.lang in _JS and key == "__proto__":
            key = None
        return owner, key

    def read(self, owner, key):
        shape = self.frame.heap.get(owner.ref)
        if key is None or shape is None:
            return UNKNOWN.via(owner.steps, self.frame.losses)
        if key == "length" and (shape.kind == "array" or shape.kind == "list" and self.lang in _JS):
            return shape.size().via(owner.steps)
        return shape.fields.get(key, UNKNOWN).via(owner.steps)

    def store(self, owner, key, value):
        shape = self.frame.heap.get(owner.ref)
        if not shape or key is None or (key == "length" and shape.kind in {"array", "list"}):
            self.frame.forget(self.lang, value.steps)
            return UNKNOWN
        if self.lang == "java" and shape.kind in {"record", "parameter"}:
            field = self.flow.owner.fields.get(owner.ref, key)
            if field is None:
                self.frame.forget(self.lang, value.steps)
                return UNKNOWN
            storage, source = field
            value = converted(value, storage).via({source})
            if shape.kind == "parameter":
                for ref, other in self.frame.heap.items():
                    if ref != owner.ref and other.kind == "parameter" and key in other.fields:
                        # Other formals can alias this object, but the assignment
                        # cannot change a different declaration on that object.
                        kept = dict(other.fields)
                        del kept[key]
                        self.frame.heap[ref] = replace(other, fields=kept)
        if shape.element:
            value = converted(value, shape.element)
        value = value.via(owner.steps)
        length = None
        if shape.kind in {"array", "list"}:
            if not key.isdecimal() or shape.length is None or int(key) >= shape.length:
                if self.lang in _JS and shape.length is not None and key == str(shape.length):
                    length = shape.length + 1
                else:
                    self.frame.forget(self.lang, value.steps)
                    return UNKNOWN
        if shape.kind == "map" and key not in shape.fields and shape.length is not None:
            if len(shape.fields) == shape.length:
                length = shape.length + 1
            else:
                shape = replace(shape, length=None)
        self.frame.heap[owner.ref] = shape.write(key, value, length=length)
        return value

    def container(self, node, receiver, args):
        """None means this is not a modeled operation. A Datum may itself contain null."""
        lang, frame = self.lang, self.frame
        if receiver is None:
            fn = node.child_by_field_name("function")
            if (lang in {"python", "go"} and fn and fn.type == "identifier" and fn.text == b"len"
                    and len(args) == 1 and (shape := frame.heap.get(args[0].ref))
                    and self.flow.owner.names.builtin(self.file, self.flow.ir.node, "len")):
                return shape.size().via(args[0].steps, {Step(self.file, node, "length")})
            return None
        shape = frame.heap.get(receiver.ref)
        method = _method(node, lang)
        if not shape or shape.kind not in {"list", "map"} or not method:
            return None
        steps = evidence(receiver.steps, frame.guards, {Step(self.file, node, "container")})
        if method == "size" and not args and lang == "java":
            return shape.size().via(steps)
        if method == "clear" and not args and lang in {"java", "python"}:
            frame.heap[receiver.ref] = Shape(shape.kind, {}, 0, steps)
            return literal(None).via(steps) if lang == "python" else UNKNOWN.via(steps)
        if shape.kind == "list":
            add = "push" if lang in _JS else {"java": "add", "python": "append"}.get(lang)
            if method == add and len(args) == 1 and shape.length is not None:
                new = shape.write(str(shape.length), args[0].via(steps), length=shape.length + 1)
                frame.heap[receiver.ref] = new
                return (new.size() if lang in _JS else literal(True if lang == "java" else None)).via(steps)
            if method == "pop" and not args and lang in _JS | {"python"} and shape.length:
                data = dict(shape.fields)
                value = data.pop(str(shape.length - 1), UNKNOWN)
                frame.heap[receiver.ref] = Shape("list", data, shape.length - 1, evidence(steps, shape.steps))
                return value.via(steps, shape.steps)
            if lang != "java":
                return None
        if not args or (key := _key(args[0], lang)) is None:
            return None
        if shape.kind == "list" and (args[0].kind != "integer" or shape.length is None
                                     or args[0].values[0] >= shape.length):
            return None
        prev = shape.fields.get(key)
        if prev is None and shape.kind == "map" and shape.length == len(shape.fields):
            prev = literal(None)
            if method == "get" and lang == "python" and len(args) == 2:
                prev = args[1]
        old = (prev or UNKNOWN).via(steps, args[0].steps, shape.steps)
        if method == "get" and (len(args) == 1 or lang == "python" and len(args) == 2):
            return old
        if method == ("put" if shape.kind == "map" else "set") and len(args) == 2 and lang == "java":
            self.store(receiver, key, args[1].via(steps, args[0].steps))
            return old
        return None
