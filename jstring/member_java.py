"""Lexical Java member selection. No class loading or inferred marker interfaces."""
from .class_state import _flags, _header, _literal, _name
from .member_paths import Method, bound, graph, need
from .model import children
from .serial_fields import _ACCESS
from .structure import position

MARKERS = ("java.lang.Cloneable", "java.io.Serializable")


def _scope(node):
    need(node.type == "class_declaration")
    bound(node.descendant_count <= 4096 and node.end_byte-node.start_byte <= 65536)
    name = _name(node).text
    get = node.child_by_field_name
    need(name != b"java" and not (get("superclass") or get("type_parameters") or get("permits")))
    flags = _flags(node, _ACCESS | {"static", "final"})
    marker = get("interfaces")
    markers = []
    if marker:
        tags = children(marker)
        need(len(tags) == 1 and tags[0].type == "type_list")
        choices = children(tags[0])
        names = {n.text for n in choices}
        markers = [s for s in MARKERS if s.encode() in names]
        need(len(markers) == len(choices), "unconfirmed direct marker")
    return flags, markers


def _field(node):
    flags = _flags(node, _ACCESS | {"final", "static", "transient"})
    fields = [v for v in children(node) if v.type == "variable_declarator"]
    need(len(fields) == 1 and node.child_by_field_name("type").text == b"int")
    var, = fields
    val = var.child_by_field_name("value")
    need(not var.child_by_field_name("dimensions") and (not val or _literal(val) == "int"))
    return _name(var).text, flags


def _paths(body, selected):
    fields, methods = set(), []
    for member in body:
        if member.type == "field_declaration":
            name, flags = _field(member)
            need(name not in fields and "static" not in flags)
            fields.add(name)
        elif member.type == "method_declaration":
            name, static, result, params = _header(member)
            flags = _flags(member, _ACCESS | {"final"})
            need(not static and result in ("void", "int") and all(t == "int" for _, t, _ in params))
            bound(len(params) <= 8)
            methods.append(Method(member, name.text, next(iter(flags & _ACCESS), "package"),
                                  tuple(p.text for p, _, _ in params), result, member.child_by_field_name("body")))
        else:
            need(False, "expected only fields and ordinary methods")
    return graph(selected, fields, methods, False)


def extract(field, model):
    body = field.parent
    need(body.type == "class_body")
    owner = body.parent
    flags, markers = _scope(owner)
    top = owner
    nested = "top"
    if owner.parent.type == "class_body":
        top = owner.parent.parent
        _scope(top)
        nested = "static" if "static" in flags else "inner"
    else:
        need("static" not in flags and not flags & {"private", "protected"})
    root = top.parent
    need(root.type == "program")
    bound(root.descendant_count <= 4096 and root.end_byte <= 65536)
    need(not root.has_error and b"\\u" not in root.text and children(root) == [top],
         "expected one plain Java class without imports or escapes")
    name, mods = _field(field)
    access = next(iter(mods & _ACCESS), "package")
    members = children(body)
    bound(len(members) <= 64)
    methods = []
    if model in ("persist", "copy"):
        need(nested == "top" and all(v.type == "field_declaration" for v in members),
             "direct markers require a class with fields alone")
        names = {_field(v)[0] for v in members}
        need(len(names) == len(members) and b"serialPersistentFields" not in names)
    elif model == "publicUse":
        need(access == "private" and nested == "top" and "static" not in mods and not markers,
             "expected a private instance field in a plain top-level class")
        methods = _paths(members, name)
    return dict(owner=position(owner), access=access, nested=nested, final="final" in mods,
                static="static" in mods, transient="transient" in mods, markers=markers, methods=methods)
