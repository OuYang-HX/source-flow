"""Local, field-only native structs. No pointer, trait or overload inference."""
from dataclasses import dataclass
import re
from weakref import proxy

from .argument_sources import _at
from .bindings import Bindings, _NESTED
from .decision_errors import Exhausted
from .model import children
from .operand_cells import _need
from .typed_calls import TypedCalls


_PLAIN = "expected an unambiguous field-only struct with scalar members"
_VALUE = "expected a complete native struct value"
_COPY = re.compile(rb"#\s*\[\s*derive\s*\(\s*(?:Clone\s*,\s*Copy|Copy\s*,\s*Clone)\s*,?\s*\)\s*\]")
_SCALARS = {"c": {b"int", b"_Bool"}, "cpp": {b"int", b"bool"},
            "rust": {b"i8", b"i16", b"i32", b"i64", b"u8", b"u16", b"u32", b"u64", b"bool"}}


def copy_marker(node):
    return (node.type == "attribute_item" and node.end_byte-node.start_byte <= 128 and _COPY.fullmatch(node.text)
            and node.next_named_sibling and node.next_named_sibling.type == "struct_item")


class FieldBindings(Bindings):
    # A tag *use* introduces no local variables. A local definition could
    # shadow our file-level declaration and is still rejected.
    _nested = _NESTED - {"struct_specifier"}

    def _statement(self, node, scope):
        if node.type == "struct_specifier":
            _need(not node.child_by_field_name("body") and node.child_by_field_name("name"), _PLAIN)
            return
        super()._statement(node, scope)


class RecordCalls(TypedCalls):
    _record_fields = True
    _storage_bindings = FieldBindings


def _token(node):
    _need(node and node.type in {"field_identifier", "type_identifier"}
          and node.end_byte - node.start_byte <= 128, _PLAIN)
    key = node.text
    _need(key.isascii() and key.decode().isidentifier(), _PLAIN)
    return key


def member(node):
    parts = [p for p in node.children if not p.is_extra]
    _need(node.type == "field_expression" and len(parts) == 3 and parts[0].type == "identifier"
          and parts[1].type == ".", _PLAIN)
    return parts[0], _token(parts[2])


@dataclass(frozen=True, slots=True)
class Layout:
    definition: object
    names: tuple
    declarations: tuple
    copyable: bool


@dataclass(slots=True)
class _Value:
    site: object
    layout: Layout
    cells: dict
    copies: tuple = ()
    by_value = True


class Records:
    """Index only the current file's immediate declarations, on explicit request."""
    def __init__(self, query, unit):
        self.lang, self.query = unit.lang, proxy(query)
        root = unit.node.parent
        _need(root and root.type in {"source_file", "translation_unit"}, _PLAIN)
        if root.named_child_count > 256:
            raise Exhausted("native declaration search limit exceeded")
        query.spend(root.named_child_count)
        self.definitions, self.cache = {}, {}
        derived = False
        for node in children(root):
            if node.type == "attribute_item":
                _need(self.lang == "rust" and not derived and copy_marker(node), _PLAIN)
                derived = True
                continue
            _need(not node.type.startswith("preproc_") and node.type not in {
                "inner_attribute_item", "impl_item", "macro_definition", "type_definition", "alias_declaration"
            }, _PLAIN)
            if node.type not in {"struct_item", "struct_specifier"}:
                _need(not derived, _PLAIN)
                continue
            name = _token(node.child_by_field_name("name"))
            _need(name not in self.definitions, _PLAIN)
            self.definitions[name] = node, derived
            derived = False
        _need(not derived, _PLAIN)

    def layout(self, hint):
        if not hint or hint.type not in {"type_identifier", "struct_specifier"}:
            return None
        if hint.type == "struct_specifier":
            _need(not hint.child_by_field_name("body") and len(children(hint)) == 1, _PLAIN)
            hint = hint.child_by_field_name("name")
        name = _token(hint)
        _need(name in self.definitions, _PLAIN)
        if name in self.cache:
            return self.cache[name]
        node, derived = self.definitions[name]
        if node.descendant_count > 1024 or node.end_byte - node.start_byte > 65536:
            raise Exhausted("native record layout limit exceeded")
        self.query.spend(node.descendant_count)
        body = node.child_by_field_name("body")
        _need(not node.has_error and body and body.type == "field_declaration_list"
              and tuple(children(node)) == (node.child_by_field_name("name"), body), _PLAIN)
        names, declarations = [], []
        for field in children(body):
            _need(field.type == "field_declaration", _PLAIN)
            kind = field.child_by_field_name("type")
            _need(kind and kind.type == "primitive_type" and kind.text in _SCALARS[self.lang], _PLAIN)
            if self.lang == "rust":
                keys = (field.child_by_field_name("name"),)
                _need(tuple(children(field)) == (*keys, kind), _PLAIN)
            else:
                keys = field.children_by_field_name("declarator")
                _need(keys and tuple(children(field)) == (kind, *keys), _PLAIN)
            for token in keys:
                key = _token(token)
                _need(key not in names, _PLAIN)
                names.append(key)
                declarations.append(token)
                if len(names) > 64:
                    raise Exhausted("native record field limit exceeded")
        _need(names, _PLAIN)
        result = Layout(node, tuple(names), tuple(declarations), self.lang != "rust" or derived)
        self.cache[name] = result
        return result

    def declared(self, slot):
        from .type_facts import _parts
        return self.layout(_parts(slot, self.lang)[0])

    def initialize(self, node):
        if self.lang == "rust":
            _need(node.type == "struct_expression", _VALUE)
            shape = self.layout(node.child_by_field_name("name"))
            fields = node.child_by_field_name("body")
            _need(shape and fields and fields.type == "field_initializer_list", _VALUE)
            cells = {}
            for pair in children(fields):
                _need(pair.type == "field_initializer", _VALUE)
                key = _token(pair.child_by_field_name("field"))
                value = pair.child_by_field_name("value")
                _need(value and key not in cells and key in shape.names and len(children(pair)) == 2, _VALUE)
                cells[key] = value, value
            _need(len(cells) == len(shape.names), _VALUE)
        else:
            decl = node.parent
            _need(node.type == "initializer_list" and decl.type == "init_declarator", _VALUE)
            slot = decl.child_by_field_name("declarator")
            _need(slot and slot.type == "identifier", _VALUE)
            shape = self.declared(slot)
            values = children(node)
            _need(shape and len(values) == len(shape.names)
                  and not any(v.type in {"initializer_pair", "initializer_list"} for v in values), _VALUE)
            cells = {key: (v, v) for key, v in zip(shape.names, values, strict=True)}
        return _Value(node, shape, cells)

    def evidence(self, record, key, row):
        layout, file = record.layout, self.query.file
        column = layout.declarations[layout.names.index(key)]
        row.update(layout=_at(file, layout.definition), declaredMember=_at(file, column),
                   copies=[_at(file, site) for site in record.copies])

    def check_slot(self, slot, record, *, copy=False):
        hint = self.declared(slot)
        _need(hint == record.layout or hint is None and self.lang == "rust"
              and slot.parent.type == "let_declaration" and not slot.parent.child_by_field_name("type"), _VALUE)
        _need(not copy or record.layout.copyable, "unverified native struct copy")
