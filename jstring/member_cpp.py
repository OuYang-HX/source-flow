"""A complete inline class, with access specified by declaration order."""
from .copy_members import _NAME, _RECORDS
from .member_paths import Method, bound, graph, need
from .model import children
from .predicates import parts
from .structure import position


def _name(node, tag="field_identifier"):
    need(node and node.type == tag and _NAME.fullmatch(node.text))
    return node.text


def _field(member):
    seq = parts(member)
    fixed = seq[0].type == "type_qualifier" and seq[0].text == b"const"
    if fixed:
        seq = seq[1:]
    if len(seq) == 5:
        need(seq[2].type == "=" and seq[3].type == "number_literal"
             and len(seq[3].text) <= 9 and seq[3].text.isdigit())
        seq = seq[:2] + seq[-1:]
    need(len(seq) == 3 and seq[0].type == "primitive_type" and seq[0].text == b"int"
         and seq[2].type == ";", "expected one ordinary integer data member")
    return _name(seq[1]), fixed


def _method(member, access):
    pieces = parts(member)
    need(len(pieces) == 3)
    result, decl, block = pieces
    need(result.type == "primitive_type" and result.text in (b"int", b"void")
         and decl.type == "function_declarator" and block.type == "compound_statement")
    method = parts(decl)
    need(len(method) == 2 and method[1].type == "parameter_list")
    params = []
    for param in children(method[1]):
        items = parts(param)
        need(param.type == "parameter_declaration" and len(items) == 2
             and items[0].type == "primitive_type" and items[0].text == b"int")
        params.append(_name(items[1], "identifier"))
    bound(len(params) <= 8)
    need(len(set(params)) == len(params))
    return Method(member, _name(method[0]), access, tuple(params), result.text.decode(), block)


def extract(field, model):
    need(model in ("open", "variable", "publicUse"), "unsupported C++ policy")
    body = field.parent
    need(body.type == "field_declaration_list" and body.parent.type in _RECORDS)
    owner = body.parent
    root = owner.parent
    need(root.type == "translation_unit" and not root.has_error)
    bound(root.descendant_count <= 4096 and root.end_byte <= 65536)
    need(children(root) == [owner] and not any(t in root.text for t in (b"#", b"%:", b"\\", b"??")),
         "expected one complete class without preprocessing")
    name = owner.child_by_field_name("name")
    _name(name, "type_identifier")
    need(parts(owner)[1:] == [name, body], "unsupported base class or class decoration")
    visibility = "private" if owner.type == "class_specifier" else "public"
    members = children(body)
    bound(len(members) <= 64)
    fields, methods = set(), []
    target = None
    for item in members:
        if item.type == "access_specifier":
            need(item.text in (b"public", b"private", b"protected"))
            visibility = item.text.decode()
        elif item.type == "field_declaration":
            key, const = _field(item)
            need(key not in fields)
            fields.add(key)
            if item == field:
                target, access, fixed = key, visibility, const
        elif item.type == "function_definition":
            if model == "publicUse":
                methods.append(_method(item, visibility))
        else:
            need(False, "unsupported class member")
    need(target is not None)
    if model == "publicUse":
        need(access == "private" and fields.isdisjoint(m.name for m in methods))
    return dict(owner=position(owner), access=access, nested="top", final=fixed,
                static=False, transient=False, markers=[], methods=graph(target, fields, methods, True))
