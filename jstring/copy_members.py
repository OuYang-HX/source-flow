"""Copy declarations of one simple C++23 class, with no object-use claims.

Separate how a member was declared from deletion of an implicit or defaulted
operation. Do not infer ownership, access, overload viability or body effects.
"""
from __future__ import annotations

import re

from tree_sitter import Node

from .structure import position


_RECORDS = {"class_specifier", "struct_specifier"}
_NAME = re.compile(rb"[A-Za-z_][A-Za-z_0-9]{0,127}")
_FUNDAMENTAL = {
    b"bool", b"char", b"char8_t", b"char16_t", b"char32_t", b"wchar_t",
    b"int", b"double", b"float", b"void",
}
_LIMIT = "copy declaration budget exceeded"


class _Unknown(Exception):
    pass


def _need(ok, reason="unsupported C++ member declaration"):
    if not ok:
        raise _Unknown(reason)


def _parts(node):
    return [n for n in node.children if not n.is_extra]


def _fundamental(node):
    if node.type == "primitive_type":
        return node.text in _FUNDAMENTAL
    return node.type == "sized_type_specifier" and all(
        piece in {b"signed", b"unsigned", b"short", b"long", b"int", b"char", b"double"}
        for piece in node.text.split())


def _record(flow, file, node, unit):
    _need(type(file) is str and len(file) <= 512 and isinstance(node, Node), "select a class definition")
    ev = flow.ev
    root = ev.root_of(file)
    _need(root and not root.has_error and root.type == "translation_unit" and getattr(unit, "node", None) == root
          and unit.lang == ev.language_of(file) == "cpp", "expected a C++ translation unit")
    data = ev._data[file]
    _need(len(data) <= 32768 and root.descendant_count <= 4096, _LIMIT)
    _need(ev.exact_node(file, *node.byte_range) == node, "class selection outside snapshot")
    _need(not any(token in data for token in (b"#", b"%:", b"??", b"\\", b"\0")),
          "preprocessing or escaped syntax outside declaration model")
    record = node.parent if node.type == "type_identifier" else node
    _need(record and record.type in _RECORDS and record.parent == root, "select a top-level class or struct")
    name = record.child_by_field_name("name")
    body = record.child_by_field_name("body")
    _need(name and name.type == "type_identifier" and _NAME.fullmatch(name.text)
          and node in (record, name) and body and body.type == "field_declaration_list",
          "expected a named class definition")
    # In particular, no derived classes. A base's virtual destructor can be
    # overridden implicitly. Keyword absence cannot establish nonvirtuality.
    _need(_parts(record)[1:] == [name, body], "class bases or decorations outside declaration model")
    visible = {name.text}
    for sibling in root.named_children:
        if sibling == record or sibling.type not in _RECORDS:
            continue
        other = sibling.child_by_field_name("name")
        if other and other.type == "type_identifier":
            _need(not sibling.child_by_field_name("body") or other.text != name.text, "multiple class definitions")
            if sibling.end_byte <= record.start_byte:
                visible.add(other.text)
    return record, name.text, body, visible


def _unwrap(declarator):
    """Follow binding order. The qualifier nearest the field applies to it."""
    layers = []
    while declarator.type in {"pointer_declarator", "reference_declarator"}:
        _need(len(layers) < 8, _LIMIT)
        parts = _parts(declarator)
        _need(len(parts) >= 2 and parts[0].type in {"*", "&", "&&"})
        quals = parts[1:-1]
        _need(all(n.type == "type_qualifier" and n.text in {b"const", b"volatile"} for n in quals))
        layers.append((parts[0].type, any(n.text == b"const" for n in quals)))
        declarator = parts[-1]
    return declarator, layers


def _self_parameter(param, owner):
    """Identify a literal self type only. Another spelling could be an alias."""
    dtype = param.child_by_field_name("type")
    _need(dtype)
    if _fundamental(dtype):
        return None
    _need(dtype.type == "type_identifier" and dtype.text == owner, "unresolved special member parameter")
    decl = param.child_by_field_name("declarator")
    parts = [n for n in _parts(param) if n != decl and n != dtype]
    _need(all(n.type == "type_qualifier" and n.text in {b"const", b"volatile"} for n in parts))
    if decl is None or decl.type == "identifier":
        return "value"
    if decl.type in {"pointer_declarator", "abstract_pointer_declarator"}:
        return None
    _need(decl.type in {"reference_declarator", "abstract_reference_declarator"})
    ref = _parts(decl)
    _need(ref and ref[0].type in {"&", "&&"} and (len(ref) == 1 or len(ref) == 2 and ref[1].type == "identifier"))
    return ref[0].type


def _form(member):
    if member.type != "function_definition":
        return "declared"
    last = _parts(member)[-1]
    if last.type == "delete_method_clause":
        return "deleted"
    if last.type == "default_method_clause":
        return "defaulted"
    _need(last.type == "compound_statement", "unsupported member definition")
    return "handwritten"


def _special(member, function, layers, owner):
    name = function.child_by_field_name("declarator")
    params = function.child_by_field_name("parameters")
    _need(name and params)
    if name.type == "destructor_name":
        return None
    if name.type in {"identifier", "field_identifier"}:
        if name.text != owner:
            return None
        _need(member.child_by_field_name("type") is None and not layers)
        assign = False
    else:
        _need(name.type == "operator_name" and [n.type for n in _parts(name)] == ["operator", "="])
        assign = True
    # Include unnamed tokens in the signature check. An ellipsis otherwise
    # disappears from named_children and can masquerade as a plain overload.
    entries = _parts(params)
    _need(all(n.type in {"(", ")", ",", "parameter_declaration", "optional_parameter_declaration"}
              for n in entries), "unsupported parameter list")
    args = [n for n in entries if n.is_named]
    _need(len(args) <= 16, _LIMIT)
    if assign:
        _need(len(args) == 1)
    elif not args or any(a.type != "optional_parameter_declaration" for a in args[1:]):
        return None
    _need(args[0].type == "parameter_declaration")
    passing = _self_parameter(args[0], owner)
    if passing is None:
        return None
    _need(assign or passing != "value")
    _need(all(n.type in {"noexcept", "ref_qualifier"} for n in _parts(function)[2:]),
          "unsupported special member qualifiers")
    _need(not any(n.type == "storage_class_specifier" and n.text == b"static" for n in _parts(member)))
    form = _form(member)
    if form == "defaulted":
        _need(len(args) == 1 and passing != "value")
        _need(not any(n.type == "type_qualifier" and n.text == b"volatile" for n in _parts(args[0])),
              "unsupported defaulted parameter type")
        if assign:
            dtype = member.child_by_field_name("type")
            _need(dtype and dtype.text == owner and layers == [("&", False)]
                  and not any(n.type == "type_qualifier" for n in _parts(member)),
                  "unsupported defaulted assignment result type")
    if passing == "&&":
        return ("move-assignment" if assign else "move-constructor"), form
    return ("copyAssignment" if assign else "copyConstructor"), form


class _Members:
    def __init__(self, file, owner, visible):
        self.file = file
        self.owner = owner
        self.visible = visible
        self.names = set()
        self.pointers = []
        self.blockers = []
        self.operations = {}
        self.moves = []

    def site(self, node):
        return dict(file=self.file, **position(node))

    def field(self, node, member, layers, dtype, static, const):
        _need(node.type == "field_identifier" and _NAME.fullmatch(node.text), "unsupported field declarator")
        _need(node.text not in self.names and node.text != self.owner, "ambiguous field name")
        self.names.add(node.text)
        if static:
            return
        _need(dtype)
        if not _fundamental(dtype):
            # Pointers and references can name an incomplete class. Never
            # transfer that permission to by-value class subobjects or aliases.
            named = dtype.type == "type_identifier" and dtype.text in self.visible
            elaborated = (dtype.type in _RECORDS and len(_parts(dtype)) == 2
                          and _parts(dtype)[1].type == "type_identifier")
            _need(layers and (named or elaborated), "unresolved member type or class subobject")
        _need(dtype.text != b"void" or layers and layers[0][0] == "*")
        if layers and layers[-1][0] in {"&", "&&"}:
            _need(len(layers) == 1)
            reason = "reference-member" if layers[0][0] == "&" else "rvalue-reference-member"
            self.blockers.append(dict(kind=reason, **self.site(node)))
            return
        if layers:
            _need(all(op == "*" for op, _ in layers))
            self.pointers.append(dict(**self.site(node), declaration=self.site(member)))
            const = layers[-1][1]
        if const:
            self.blockers.append(dict(kind="const-member", **self.site(node)))

    def read(self, member):
        _need(member.type in {"field_declaration", "declaration", "function_definition"},
              "unsupported member or template")
        decls = member.children_by_field_name("declarator")
        _need(0 < len(decls) <= 64, _LIMIT if len(decls) > 64 else "missing declarator")
        parts = _parts(member)
        dtype = member.child_by_field_name("type")
        storage = {p.text for p in parts if p.type == "storage_class_specifier"}
        qualifiers = {p.text for p in parts if p.type == "type_qualifier"}
        for decl in decls:
            node, layers = _unwrap(decl)
            if node.type != "function_declarator":
                static = b"static" in storage
                allowed = {b"const", b"volatile", b"mutable"}
                if static:
                    allowed.update({b"constexpr", b"constinit"})
                _need(member.type == "field_declaration" and storage <= {b"static", b"inline"}
                      and qualifiers <= allowed)
                self.field(node, member, layers, dtype, static, b"const" in qualifiers)
                continue
            info = _special(member, node, layers, self.owner)
            if info:
                key, form = info
                _need(len(decls) == 1 and key not in self.operations, "multiple special member declarations")
                self.operations[key] = form, self.site(member)
                if key.startswith("move-"):
                    self.moves.append(dict(kind=key, **self.site(member)))

    def copy(self, key):
        form, site = self.operations.get(key, ("implicit", None))
        causes = []
        if form == "implicit" and self.moves:
            # [class.copy.ctor] and [class.copy.assign] delete an implicit
            # copy directly. An explicitly defaulted member is different.
            status, causes = "deleted", self.moves
        elif form in {"implicit", "defaulted"}:
            causes = [item for item in self.blockers
                      if key == "copyAssignment" or item["kind"] == "rvalue-reference-member"]
            status = "deleted" if causes else "defaulted"
        else:
            status = "unknown" if form == "declared" else form
        return dict(form=form, status=status, site=site,
                    causes=[dict(c, byteOffset=c["byteOffset"].copy()) for c in causes])


def describe(flow, file, node, unit):
    """Select a complete class/struct specifier or its declared type name."""
    site = position(node) if isinstance(node, Node) else dict(line=None, byteOffset=None)
    try:
        record, owner, body, visible = _record(flow, file, node, unit)
        declarations = [n for n in body.named_children if not n.is_extra and n.type != "access_specifier"]
        _need(len(declarations) <= 128, _LIMIT)
        members = _Members(file, owner, visible)
        for member in declarations:
            members.read(member)
            _need(len(members.names) <= 128, _LIMIT)
        ctor, assign = members.copy("copyConstructor"), members.copy("copyAssignment")
        complete = "unknown" not in {ctor["status"], assign["status"]}
        return dict(kind="copy-members", complete=complete, **site, record=members.site(record),
                    pointers=members.pointers, copyConstructor=ctor, copyAssignment=assign,
                    reasons=[] if complete else ["copy member declared without an in-class definition"],
                    assumptions=["C++23 declaration rules", "standalone source without external preprocessing"])
    except _Unknown as exc:
        empty = dict(form="unknown", status="unknown", site=None, causes=[])
        return dict(kind="copy-members", complete=False, reasons=[str(exc)], **site, record=None,
                    assumptions=[], pointers=[], copyConstructor=empty, copyAssignment=dict(empty, causes=[]))
