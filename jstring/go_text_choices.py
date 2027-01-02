"""Closed Go syntax for the function-local Boolean text partition."""
from .decision_errors import Exhausted
from .go_packages import standard_name
from .guard_values import expect
from .predicates import declared
from .structure import _walk

_ALLOWED = {
    "function_declaration", "parameter_list", "parameter_declaration", "type_identifier",
    "block", "statement_list", "return_statement", "if_statement", "expression_statement",
    "expression_list", "short_var_declaration", "assignment_statement", "var_declaration",
    "var_spec", "identifier", "parenthesized_expression", "binary_expression", "unary_expression",
    "true", "false", "interpreted_string_literal", "interpreted_string_literal_content",
    "call_expression", "argument_list",
}
_RESERVED = {b"bool", b"string", b"true", b"false", b"nil", b"_"}


def _children(node):
    return [c for c in node.named_children if not c.is_extra]


def _imports(root):
    # The shared Go declaration index covers explicit aliases. An implicit
    # qualifier can differ from the last component of its import path.
    pending = [c for c in root.named_children if c.type == "import_declaration"]
    names = set()
    while pending:
        item = pending.pop()
        if item.type != "import_spec":
            pending.extend(_children(item))
            continue
        alias = item.child_by_field_name("name")
        if alias:
            expect(alias.text != b".", "unverified Go import scope")
            names.add(alias.text)
        else:
            path = item.child_by_field_name("path")
            expect(path and path.end_byte - path.start_byte <= 130, "unverified Go import path")
            name = standard_name(path.text[1:-1].decode())
            expect(name, "unverified Go import name")
            names.add(name.encode())
    return names


def check(flow, file, fn, selected, bindings, *, composed=False, observe_argument=False, allow_exit=False, transforms=False,
          common_literals=False, argument_count=None):
    root = flow.ev.root_of(file)
    expect(fn.parent == root and not root.has_error, "expected a top-level Go function")
    if root.descendant_count > 200_000 or root.end_byte > 262144:
        raise Exhausted("Go text choice context limit exceeded")
    expect(b"\x00" not in fn.text and b"\xef\xbb\xbf" not in fn.text, "unsupported Go source character")
    # The generic primitive-context check returns False for both ambiguous
    # declarations and a depleted index. Keep the latter distinct here, even
    # after a previous query cached an incomplete package index.
    index = flow.resolver._index("go")
    imports = _imports(root)
    expect(not imports.intersection(_RESERVED - {b"_"}), "shadowed Go primitive")
    result = fn.child_by_field_name("result")
    helper = composed and selected == fn.child_by_field_name("name")
    expect(helper or not result or declared(fn, "go", result=True) == "string", "expected a plain Go result")
    body = fn.child_by_field_name("body")
    lists = _children(body)
    expect(len(lists) == 1 and lists[0].type == "statement_list", "expected Go statements")
    statements = _children(lists[0])
    expect(statements and statements[-1].type in {"return_statement", "expression_statement"},
           "expected a final Go read")
    tail = statements[-1]
    expect(helper or tail.start_byte <= selected.start_byte and selected.end_byte <= tail.end_byte,
           "expected a final Go read")
    calls = []
    groups = getattr(bindings, "groups", {})
    checked_imports = set()
    for item, _ in _walk(fn, 4096):
        kind = item.type
        if transforms and kind in {"selector_expression", "field_identifier", "int_literal", "slice_expression"}:
            if kind == "selector_expression":
                receiver = item.child_by_field_name("operand")
                expect(receiver and receiver.type == "identifier"
                       and receiver.text in (b"strings", b"path")
                       and not bindings.declaration(receiver), "unexpected Go qualifier")
                if receiver.text not in checked_imports:
                    from .literal_text import go_import
                    go_import(root, receiver.text)
                    expect(file in index.tables and receiver.text.decode() not in index.tables[file],
                           "ambiguous Go import binding")
                    checked_imports.add(receiver.text)
            continue
        if common_literals and kind=="escape_sequence" and item.parent.type=="interpreted_string_literal":
            continue
        expect(kind in _ALLOWED, "unsupported Go text choice syntax")
        if kind == "identifier":
            expect(item.text not in _RESERVED, "uncertain Go binding")
            if transforms and item.parent.type == "selector_expression":
                expect(item.text in checked_imports and not bindings.declaration(item), "unexpected Go qualifier")
            elif item.parent.type not in {"function_declaration", "call_expression"}:
                expect(bindings.declaration(item) is not None, "expected a local Go binding")
        elif kind == "expression_list":
            expect(item.parent in groups or len(_children(item)) == 1, "expected a single Go expression")
        elif kind == "if_statement":
            expect(not item.child_by_field_name("initializer"), "unexpected Go if initializer")
        elif kind == "unary_expression":
            op = item.child_by_field_name("operator")
            expect(op and op.type == "!", "expected Go Boolean negation")
        elif kind == "binary_expression":
            op = item.child_by_field_name("operator")
            expect(op and op.type in {"+", "&&", "||"}, "unsupported Go operator")
        elif kind in {"short_var_declaration", "assignment_statement"}:
            if item in groups:
                continue
            left = _children(item.child_by_field_name("left"))
            op = item.child_by_field_name("operator")
            expect(len(left) == 1 and left[0].type == "identifier"
                   and (kind == "short_var_declaration" or op and op.type == "="),
                   "expected one plain Go assignment")
        elif kind == "var_spec":
            hint = item.child_by_field_name("type")
            expect(len(item.children_by_field_name("name")) == 1
                   and (not hint or hint.text in {b"bool", b"string"}), "unsupported Go local")
        elif kind == "call_expression":
            calls.append(item)
    if composed:
        from .go_composed import check_types
        return check_types(flow, file, fn, selected, bindings, imports, tail, observe_argument=observe_argument,
                           allow_exit=allow_exit, transforms=transforms, argument_count=argument_count)
    if calls:
        # Never follow the call or use its return value. Resolve the name
        # solely to rule out conversions, function variables and other calls.
        expect(len(calls) == 1 and calls[0].start_byte >= tail.start_byte,
               "unexpected call before Go read")
        call = calls[0]
        name = call.child_by_field_name("function")
        expect(name and name.type == "identifier" and name.text not in imports,
               "expected a direct Go call")
        target = flow.resolver.resolve(file, call)
        expect(len(target.params) == 1 and declared(target.params[0], "go") == "string",
               "expected a single Go text parameter")
