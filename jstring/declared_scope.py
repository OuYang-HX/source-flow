"""Small, acyclic TypeScript type namespaces, separate from runtime bindings."""
from __future__ import annotations

from .guard_values import expect


def _items(node):
    expect(node and node.child_count <= 256, "type scope limit exceeded")
    return [c for c in node.named_children if not c.is_extra]


def _top(item):
    if item.type == "export_statement":
        return item.child_by_field_name("declaration") or item
    return item


def frames(root, owner):
    """Outer-to-inner scopes visible from a function's parameter annotations."""
    scopes = [root]
    if owner == root:
        return scopes
    outer = owner
    while True:
        expect(len(scopes) <= 8 and outer.type in {"function_declaration", "arrow_function"}
               and not outer.child_by_field_name("type_parameters")
               and not any(c.type in {"async", "*"} for c in outer.children),
               "expected an ordinary function boundary")
        parent = outer.parent
        if outer.type == "arrow_function":
            expect(parent and parent.type == "variable_declarator"
                   and parent.child_by_field_name("name").type == "identifier"
                   and parent.parent.type == "lexical_declaration" and _items(parent.parent) == [parent],
                   "expected a single lexical arrow function")
            parent = parent.parent.parent
        if parent.type == "export_statement":
            parent = parent.parent
        if parent == root:
            return [root, *reversed(scopes[1:])]
        expect(parent.type == "statement_block" and parent.parent
               and parent.parent.child_by_field_name("body") == parent
               and parent.descendant_count <= 4096, "unsupported outer type scope")
        scopes.append(parent)
        outer = parent.parent


def aliases(scopes):
    """Keep declaration levels so outer aliases cannot see names in child scopes."""
    table = {}
    for level, scope in enumerate(scopes):
        for child in _items(scope):
            item = _top(child)
            if item.type in {"function_declaration", "lexical_declaration", "expression_statement",
                             "if_statement", "empty_statement", "return_statement"}:
                continue
            if item.type == "ambient_declaration":
                items = _items(item)
                if len(items) == 1 and items[0].type == "lexical_declaration":
                    continue
            expect(item.type == "type_alias_declaration" and len(table) < 64
                   and item.descendant_count <= 512 and item.end_byte - item.start_byte <= 8192,
                   "open or excessive type namespace")
            name = item.child_by_field_name("name")
            expect(name and name.end_byte - name.start_byte <= 128 and b"\\" not in name.text
                   and name.text not in table, "ambiguous type name")
            table[name.text] = level, item
    return table


def _safe_name(name):
    return (name and name.type == "identifier" and name.end_byte - name.start_byte <= 128
            and name.text != b"undefined" and b"\\" not in name.text)


def ordinary_undefined(scopes):
    """Do not mistake a shadowed runtime binding for the global undefined."""
    for scope in scopes:
        for child in _items(scope):
            item = _top(child)
            if item.type in {"type_alias_declaration", "empty_statement", "return_statement"}:
                continue
            if item.type == "function_declaration":
                name = item.child_by_field_name("name")
                if not _safe_name(name):
                    return False
                continue
            if item.type == "lexical_declaration":
                if all(_safe_name(x.child_by_field_name("name")) for x in _items(item)):
                    continue
            return False
        if scope.parent:
            params = scope.parent.child_by_field_name("parameters")
            if not params:
                return False
            for param in _items(params):
                name = param.child_by_field_name("pattern")
                if not _safe_name(name):
                    return False
    return True
