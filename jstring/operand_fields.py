"""Resolve a demanded, explicitly initialized local field or mapping item.

Member names are private lookup keys. Only their source positions enter a
report. The array and record modes share the same bounded prefix replay.
"""
from dataclasses import dataclass

from . import object_syntax as syntax
from .argument_sources import _at
from .decision_errors import Exhausted
from .guards import _strip
from .model import children
from .operand_cells import _Prefix, _need
from .scalar import _JS


@dataclass
class _Record:
    site: object
    cells: dict
    declared: dict | None = None
    by_value = False


@dataclass(frozen=True, slots=True)
class _Default:
    """An implicit field value has a declaration site and an allocation."""
    declaration: object
    allocation: object
    kind: str
    type = "java-field-default"

    @property
    def start_point(self):
        return self.declaration.start_point

    @property
    def start_byte(self):
        return self.declaration.start_byte

    @property
    def end_byte(self):
        return self.declaration.end_byte


def _plain_class(query, node):
    # Resolve a single top-level, field-only Java class from this source.
    # Reject inheritance and hidden initialization, even on unselected fields.
    hint = node.child_by_field_name("type")
    plain = syntax.members(node, "java") == ()
    _need(hint and hint.type == "type_identifier" and (plain or hasattr(query, "writers")
          and node.type == "object_creation_expression" and node.child_by_field_name("arguments")
          and children(node) == [hint, node.child_by_field_name("arguments")]
          and not any(c.type == "." for c in node.children)), "expected a plain local object creation")
    owner = query.unit.node.parent.parent
    root = owner.parent
    _need(owner.type == "class_declaration" and root and root.type == "program")
    if root.named_child_count > 256 or owner.named_child_count > 128:
        raise Exhausted("field declaration search limit exceeded")
    body = owner.child_by_field_name("body")
    if body.named_child_count > 256:
        raise Exhausted("field scope limit exceeded")
    query.spend(root.named_child_count + body.named_child_count)
    classes = [c for c in children(root) if c.type == "class_declaration"]
    for item in children(body):
        if not item.type.endswith("_declaration") or item.type in {
                "method_declaration", "field_declaration", "constructor_declaration"}:
            continue
        _need(hasattr(query, "writers") and item.type == "class_declaration")
        from .symbols import _modifiers
        _need("static" in _modifiers(item), "expected a static nested record")
        classes.append(item)
    matches = [c for c in classes if c.child_by_field_name("name").text == hint.text]
    _need(len(matches) == 1 and not matches[0].has_error, "unresolved local record class")
    cls = matches[0]
    if cls.descendant_count > 1024:
        raise Exhausted("field layout limit exceeded")
    query.spend(cls.descendant_count)
    _need(all(c.type in {"modifiers", "identifier", "class_body"} for c in children(cls)))
    names, constructor = {}, None
    kinds = {b"int": "zero", b"boolean": "false", b"String": "null"}
    local_types, methods = None, []
    for field in children(cls.child_by_field_name("body")):
        if field.type == "method_declaration" and hasattr(query, "writers"):
            methods.append(field)
            continue
        if not plain and field.type == "constructor_declaration":
            _need(constructor is None and field.child_by_field_name("name").text == hint.text,
                  "ambiguous constructor")
            constructor = field
            continue
        _need(field.type == "field_declaration", "expected only plain record fields")
        typ = field.child_by_field_name("type")
        initial = kinds.get(typ.text)
        if initial is None:
            _need(hasattr(query, "writers") and typ.type == "type_identifier",
                  "expected only plain scalar fields")
            if local_types is None:
                from collections import Counter
                local_types = Counter(c.child_by_field_name("name").text for c in classes)
            _need(local_types[typ.text] == 1, "expected a unique local reference class")
            # Byte strings keep reference types disjoint from scalar default tags.
            initial = typ.text
        for child in children(field):
            if child.type == "modifiers":
                _need(all(t.type in {"public", "private", "protected"} or t.is_extra for t in child.children))
        for decl in field.children_by_field_name("declarator"):
            name = decl.child_by_field_name("name")
            _need(name and not decl.child_by_field_name("dimensions") and not decl.child_by_field_name("value"))
            token = name.text.decode()
            _need(token not in names)
            names[token] = (name, initial)
    _need(names and len(names) <= 64)
    _need(plain or constructor is not None, "missing local constructor")
    return names, constructor, methods


def component(node, lang):
    if lang in {"c", "cpp", "rust"}:
        from .native_records import member
        return member(node)
    return syntax.access(node, lang)


class _Fields(_Prefix):
    reads = stores = {"field_expression", "field_access", "member_expression", "subscript", "subscript_expression", "index_expression"}
    allocations = {"object_creation_expression", "dictionary", "object", "composite_literal",
                   "initializer_list", "struct_expression"}

    def __init__(self, query):
        super().__init__(query)
        self.records = getattr(self.bindings, "records", None)
        _need(self.lang not in {"c", "cpp", "rust"} or self.records, "expected native field bindings")

    def copy_slot(self, slot, original):
        if self.records:
            self.records.check_slot(slot, original, copy=True)
        else:
            super().copy_slot(slot, original)

    def update(self, ins):
        if (self.lang == "java" and hasattr(self.query, "writers")
                and ins.action.kind == "expr" and ins.action.value is not None):
            call = _strip(ins.action.value)
            if call.type == "method_invocation" and call.child_by_field_name("object"):
                from .record_accessors import write
                _need(not ins.conditional and not ins.action.compound)
                write(self, call)
                return
        if hasattr(self, "links") and self.links.update(ins):
            return
        super().update(ins)
        if self.records and ins.slot in self.objects:
            record, receiver = self.objects[ins.slot]
            self.records.check_slot(ins.slot, record)
            if _strip(ins.action.value).type == "identifier":
                record.copies += (receiver,)

    def initialize(self, value):
        if self.lang == "java":
            fields, ctor, methods = _plain_class(self.query, value)
            record = _Record(value, {}, fields)
            if methods:
                from .record_accessors import summaries
                record.accessors = summaries(methods, fields)
            if not hasattr(self, "links") and any(isinstance(kind, bytes) for _, kind in fields.values()):
                from .record_links import Links
                self.links = Links(self)
            if ctor is not None:
                from .record_constructor import populate
                populate(self, record, ctor)
            return record
        self.check(value)
        if self.records:
            return self.records.initialize(value)
        if self.lang == "go":
            spec = value.child_by_field_name("type")
            _need(spec and spec.type == "map_type" and spec.child_by_field_name("key").text == b"string"
                  and spec.child_by_field_name("value").text in (b"int", b"bool", b"string"))
        items = syntax.members(value, self.lang)
        _need(items is not None and all(v.type != "shorthand_property_identifier" for _, v in items),
              "expected distinct explicit mapping entries")
        return _Record(value, {k: (v, v) for k, v in items})

    def store(self, ins):
        result = super().store(ins)
        if hasattr(self, "links"):
            self.links.remember(result[2], self.path)
        return result

    def access(self, node):
        pair = component(node, self.lang)
        if hasattr(self, "links"):
            _need(pair and pair[1] is not None)
            record, via, self.path = self.links.resolve(pair[0])
            self.verify(record, pair[1])
            return record, via, pair[1]
        _need(pair and pair[0].type == "identifier" and pair[1] is not None, "expected a literal field key")
        base, key = pair
        slot = self.bindings.declaration(base)
        _need(slot in self.objects, "unknown record receiver")
        record, via = self.objects[slot]
        self.verify(record, key)
        return record, via, key

    def verify(self, record, key):
        if self.records:
            _need(key in record.layout.names, "unknown struct member")
        elif self.lang == "java":
            _need(key in record.declared, "field outside the supplied record")
            _need(not isinstance(record.declared[key][1], bytes), "expected scalar field, not a record link")
            # Instantiate only the requested slot. A branch that leaves the
            # field alone can inherit this value just like an explicit write.
            if hasattr(self.query, "writers") and key not in record.cells:
                decl, initial = record.declared[key]
                record.cells[key] = (_Default(decl, record.site, initial), record.site)
        elif self.lang in _JS:
            _need(key != "__proto__" and key in record.cells, "expected an own data property")
        else:
            _need(key.startswith("s:"), "expected an explicit string key")

    def read(self, node, row, record, key):
        _need(key in record.cells, "no verified write to this member")
        parts = children(node)
        _need(len(parts) == 2)
        row["member"] = _at(self.query.file, parts[1])
        if hasattr(self, "links") and self.path:
            row["receiverLinks"] = self.links.capture(self.path)
        if self.records:
            self.records.evidence(record, key, row)
        return "field", self.sources(record.cells[key], row)


def resolve(query, node, row):
    if (node.type == "method_invocation" and query.unit.lang == "java"
            and hasattr(query, "writers") and node.child_by_field_name("object")):
        from .record_accessors import read
        return read(_Fields(query), node, row)
    if node.type in _Fields.reads:
        return _Fields(query).lookup(node, row)
    return None
