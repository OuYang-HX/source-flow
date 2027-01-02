"""Resolve direct optional-value functions in a closed, explicitly supplied scope."""
from .direct_calls import parameters
from .handle_syntax import call, identifier, module
from .model import children
from .name_checks import _ECMA, _TS, _name
from .predicates import parts
from .range_c_links import Book as Native
from .range_links import declarations, path
from .range_program import limit, need
from .ticket_returns import _header, _one, _signature


_SIGNATURE = "expected a plain function passing optional values by value"


def _pointer(ptr, kind):
    return (ptr.type == "pointer_declarator" and len(parts(ptr)) == 2
            and parts(ptr)[0].type == "*" and parts(ptr)[1].type == kind)


class PointerBook(Native):
    @staticmethod
    def signature(row):
        definition = row.type == "function_definition"
        tokens = parts(row)
        internal = bool(tokens and tokens[0].type == "storage_class_specifier" and tokens[0].text == b"static")
        if internal:
            tokens = tokens[1:]
        need((definition or row.type == "declaration") and len(tokens) == 3
             and tokens[-1].type == ("compound_statement" if definition else ";")
             and tokens[0].type == "primitive_type", _SIGNATURE)
        kind, head = tokens[0].text, tokens[1]
        if kind == b"int":
            need(_pointer(head, "function_declarator"), _SIGNATURE)
            head = _one(head)
        else:
            need(kind == b"void" and head.type == "function_declarator", _SIGNATURE)
        fields = parts(head)
        need(len(fields) == 2 and fields[1].type == "parameter_list", _SIGNATURE)
        name, args = _name(fields[0]), children(fields[1])
        seq = parts(fields[1])
        limit(len(args) <= 8)
        if not args or len(args) == 1 and args[0].text == b"void":
            need(len(seq) == 2 + len(args) and (definition or args), _SIGNATURE)
            return name, internal, (kind, 0)
        need(len(seq) == len(args) * 2 + 1 and seq[1:-1:2] == args
             and all(t.type == "," for t in seq[2:-1:2]), _SIGNATURE)
        for arg in args:
            pair = parts(arg)
            need(arg.type == "parameter_declaration" and len(pair) == 2
                 and pair[0].type == "primitive_type" and pair[0].text == b"int"
                 and (_pointer(pair[1], "identifier") or not definition
                      and pair[1].type == "abstract_pointer_declarator" and pair[1].text == b"*"), _SIGNATURE)
        return name, internal, (kind, len(args))


def _annotation(typ, lang):
    need(typ, _SIGNATURE)
    if lang in _TS:
        union = _one(typ)
        fields = parts(union)
        need(union.type == "union_type" and len(fields) == 3 and fields[1].type == "|", _SIGNATURE)
        a, b = fields[0], fields[2]
        if a.text == b"null":
            a, b = b, a
        need(a.type in {"type_identifier", "predefined_type"} and b.text == b"null", _SIGNATURE)
    elif lang == "java":
        need(typ.type == "type_identifier", _SIGNATURE)
    elif lang == "go":
        need(typ.type == "pointer_type" and typ.text.replace(b" ", b"") == b"*int", _SIGNATURE)
    elif lang == "rust":
        need(typ.type == "generic_type" and typ.text.replace(b" ", b"") == b"Option<i32>", _SIGNATURE)


def helper(fn, lang, *, procedure=False):
    """Check the declaration independently from the expression that references it."""
    limit(fn.descendant_count <= 2048)
    args, body = parameters(fn, lang), fn.child_by_field_name("body")
    limit(len(args) <= 8)
    if lang in {"c", "cpp"}:
        _, _, shape = PointerBook.signature(fn)
        need(shape == (b"void" if procedure else b"int", len(args)), _SIGNATURE)
    elif lang in ("python", "javascript"):
        _signature(fn, lang, args, exported=True, procedure=procedure)
    else:
        key = {"java": "type", "go": "result"}.get(lang, "return_type")
        result = fn.child_by_field_name(key)
        if not procedure:
            _annotation(result, lang)
        if lang in _TS:
            need([t.type for t in parts(fn)] == ["function", "identifier", "formal_parameters",
                  "type_annotation", "statement_block"], _SIGNATURE)
            need(fn.parent.type in ("program", "export_statement"), _SIGNATURE)
            need(not procedure or result and _one(result).text == b"void", _SIGNATURE)
        else:
            _header(fn, lang, procedure=procedure, scalar=None if procedure else result.text)
        for p in args:
            decl = p.parent
            typ = decl.child_by_field_name("type")
            _annotation(typ, lang)
            if lang == "go":
                need(children(decl) == [*decl.children_by_field_name("name"), typ], _SIGNATURE)
            else:
                need(children(decl) == ([typ, p] if lang == "java" else [p, typ]), _SIGNATURE)
    rows = children(body)
    if lang == "go" and rows:
        need(len(rows) == 1 and rows[0].type == "statement_list", _SIGNATURE)
        rows = children(rows[0])
    limit(len(rows) <= 48)
    need(rows, "missing optional return")
    for p in args:
        identifier(p, lang)
    return args, rows


class Links:
    def __init__(self, ev, file, lang, fn, mode, *, callers=None):
        self.lang, self.mode, self.calls, self.source = lang, mode, 0, file
        self.book, self.table, self.reverse = None, None, None
        if callers == "snapshot":
            if lang in {"c", "cpp"}:
                from .range_reverse import Index
                self.reverse = Index(ev, path(file), lang, fn, PointerBook)
            else:
                _, expansion = declarations(ev, file, lang, fn, {"callers":"snapshot"})
                self.reverse = expansion.reverse
            self.book = self.reverse.book
        elif mode != "snapshot":
            self.table = module(ev, file, lang, fn)
        elif lang in {"c", "cpp"}:
            self.book = PointerBook(ev, path(file), fn)
        else:
            _, expansion = declarations(ev, file, lang, fn, {"helpers":"snapshot"})
            self.book = expansion.links

    def check_markers(self, owner, markers):
        if self.table is not None:
            names = {key.encode() for key in self.table}
        elif self.lang in {"python", "go"}:
            names = {key for key in markers if self.book.declares(owner, key)}
        else:
            file = self.book.file_of(owner)
            if self.lang in _ECMA:
                names = self.book.scopes[file][0].keys()
            elif self.lang == "rust":
                names = self.book.scopes[file].keys()
            elif self.lang == "java":
                names = {_name(f.child_by_field_name("name")) for f in children(owner.parent)}
            else:
                names = self.book.visible[file].keys()
        need(not markers.intersection(names), "expected external optional markers")

    def resolve(self, owner, node, locals_, stack):
        need(self.mode, "unresolved optional transformation")
        self.calls += 1
        limit(len(stack) <= 6 and self.calls <= 24)
        if self.book is not None:
            fn, name, args = self.book.resolve(owner, node, locals_)
            file = path(self.book.file_of(fn))
        else:
            name, args = call(node, self.lang)
            fn, file = self.table.get(name.decode()), self.source
            need(fn and name not in locals_, "missing or shadowed optional helper")
            if self.lang in {"c", "cpp"}:
                need(fn.start_byte < node.start_byte, "optional helper not yet visible")
        need(fn not in stack, "recursive optional projection")
        return file, fn, name, args
