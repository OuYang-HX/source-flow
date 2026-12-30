"""Closed Java holder layouts for the composed-text interpreter."""
import re

from .decision_errors import Exhausted
from .guard_values import expect
from .guards import _MAX_DEPTH, _strip
from .model import children
from .predicates import parts
from .structure import _walk
from .ticket_returns import _JAVA_RESERVED

_SHAPE = "expected a plain static nested holder with writable String fields"
_LOCAL = "expected a local reference of one verified holder type"
_ACCESS = {"private", "protected", "public"}
_RESERVED = _JAVA_RESERVED | {b"String", b"java", b"var", b"record", b"sealed", b"permits", b"yield"}


def _name(node):
    expect(node and node.type == "identifier" and len(node.text) <= 256
           and re.fullmatch(rb"[A-Za-z_$][A-Za-z_$0-9]*", node.text)
           and node.text not in _JAVA_RESERVED, _SHAPE)
    return node.text


def _declaration(node, allowed):
    tokens = parts(node)
    flags = set()
    if tokens and tokens[0].type == "modifiers":
        for token in parts(tokens.pop(0)):
            expect(token.type in allowed and token.type not in flags, _SHAPE)
            flags.add(token.type)
        expect(len(flags & _ACCESS) <= 1, _SHAPE)
    return flags, tokens


def _class(node, nested):
    expect(node.type == "class_declaration", _SHAPE)
    flags, tokens = _declaration(node, _ACCESS | {"static", "final"} if nested else {"public", "final"})
    expect(("static" in flags) == nested and [n.type for n in tokens] ==
           ["class", "identifier", "class_body"], _SHAPE)
    name = _name(tokens[1])
    expect(name not in _RESERVED, _SHAPE)
    return name, tokens[2]


def _fields(body):
    fields = {}
    for member in children(body):
        expect(member.type == "field_declaration", _SHAPE)
        _, tokens = _declaration(member, _ACCESS)
        expect(len(tokens) >= 3 and tokens[0].text in {b"String", b"java.lang.String"}
               and tokens[-1].type == ";", _SHAPE)
        for decl in tokens[1:-1]:
            if decl.type == ",":
                continue
            expect(decl.type == "variable_declarator" and not decl.child_by_field_name("dimensions"), _SHAPE)
            name = _name(decl.child_by_field_name("name"))
            value = decl.child_by_field_name("value")
            expect(name not in fields and (value is None or value.type == "string_literal"), _SHAPE)
            fields[name] = decl, value
    expect(fields, _SHAPE)
    return fields


def _layouts(paths):
    root = paths.flow.ev.root_of(paths.file)
    if root.end_byte > 262144 or root.descendant_count > 8192:
        raise Exhausted("Java holder file limit exceeded")
    paths.spend(root.descendant_count)
    expect(not root.has_error and b"\\u" not in root.text, _SHAPE)
    top = children(root)
    expect(len(top) == 1, _SHAPE)
    owner, body = _class(top[0], False)
    expect(paths.unit.node.parent == body, _SHAPE)
    layouts = {}
    for member in children(body):
        if member.type == "method_declaration":
            continue
        name, nested = _class(member, True)
        expect(name != owner and name not in layouts, _SHAPE)
        layouts[name] = _fields(nested)
    return layouts


def _reference(paths, node, types, sites, depth=0):
    # Check both arms even for constant conditions. Java fixes a var's
    # inferred type at declaration, independently of later assignments.
    if depth > _MAX_DEPTH:
        raise Exhausted("Java holder type depth exceeded")
    expect(node is not None, _LOCAL)
    paths.spend()
    node = _strip(node)
    if node.type == "identifier":
        return types.get(paths.ir.bindings.declaration(node))
    if node.type == "ternary_expression":
        yes = _reference(paths, node.child_by_field_name("consequence"), types, sites, depth + 1)
        no = _reference(paths, node.child_by_field_name("alternative"), types, sites, depth + 1)
        expect(yes == no, _LOCAL)
        return yes
    return sites.get(node)


def prepare(paths):
    """Check syntax once per query. Return allocation site -> field layout."""
    nodes = [n for n, _ in _walk(paths.unit.node, 4096)]
    if not any(n.type == "object_creation_expression" for n in nodes):
        return {}
    layouts = _layouts(paths)
    sites = {}
    for node in nodes:
        expect(node.type not in {"type_parameters", "class_declaration", "interface_declaration",
                                 "enum_declaration", "record_declaration", "cast_expression"}, _SHAPE)
        if node.type == "object_creation_expression":
            tokens = parts(node)
            expect([n.type for n in tokens] == ["new", "type_identifier", "argument_list"]
                   and [n.type for n in parts(tokens[2])] == ["(", ")"]
                   and tokens[1].text in layouts, _SHAPE)
            sites[node] = tokens[1].text

    # Reject shadowed locals even when a nested block would otherwise
    # produce a different lexical slot for the same spelling.
    expect(len({_name(slot) for slot in paths.ir.slots}) == len(paths.ir.slots), _LOCAL)
    types = {}
    immutable = set()
    writes = [ins for code in paths.ir.code for ins in code if ins.action.kind == "bind"]
    for ins in sorted(writes, key=lambda i: i.action.target.start_byte):
        slot, action = ins.slot, ins.action
        value = _reference(paths, action.value, types, sites) if action.value else None
        if action.target == slot and slot.parent.type == "variable_declarator":
            decl = slot.parent.parent
            typ = decl.child_by_field_name("type")
            expect(typ and decl.type == "local_variable_declaration", _LOCAL)
            if typ.text in layouts or value is not None:
                flags, tokens = _declaration(decl, {"final"})
                expect(not slot.parent.child_by_field_name("dimensions")
                       and (typ.text in layouts or typ.text == b"var" and len(tokens) == 3)
                       and (not flags or action.value is not None), _LOCAL)
                if flags:
                    immutable.add(slot)
                types[slot] = value if typ.text == b"var" else typ.text
                paths.hints[slot] = "infer"
        else:
            expect(slot not in immutable, _LOCAL)
        if action.value is not None:
            expect(types.get(slot) == value, _LOCAL)
    return {site: layouts[name] for site, name in sites.items()}
