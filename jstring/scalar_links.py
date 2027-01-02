"""Check direct helper signatures with text and scalar arguments before lowering bodies."""
from .direct_calls import parameters
from .handle_syntax import call, identifier
from .model import children
from .name_checks import _TS, _name
from .predicates import parts
from .range_c_links import Book as Native
from .range_program import limit, need
from .range_python_links import Book as Python
from .ticket_returns import _header, _one, _return_expression
from .value_links import ValueLinks


_SHAPE = "expected a plain synchronous text or integer helper"
_TYPES = {"python": (b"str", b"int"), "java": (b"String", b"int"), "go": (b"string", b"int"),
          "rust": (b"&str", b"usize"), **dict.fromkeys(_TS, (b"string", b"number"))}


def _kind(typ, lang):
    if lang == "javascript" or lang == "python" and not typ:
        need(not typ, _SHAPE)
        return None
    need(typ, _SHAPE)
    if lang in _TS:
        typ = _one(typ)
    text, number = _TYPES[lang]
    need(typ.text in (text, number), _SHAPE)
    return "text" if typ.text == text else "number"


def _native_type(fields, kind, lang, *, unnamed=False):
    if lang == "c" and len(fields) == 3 and [x.text for x in fields[:2]] == [b"const", b"char"]:
        ptr = parts(fields[2])
        if unnamed and fields[2].type == "abstract_pointer_declarator" and fields[2].text == b"*":
            return "text", None
        need(fields[2].type == "pointer_declarator" and len(ptr) == 2 and ptr[0].type == "*"
             and ptr[1].type == kind, _SHAPE)
        return "text", ptr[1]
    need(len(fields) == 2 and fields[1].type == kind or unnamed and len(fields) == 1, _SHAPE)
    t = fields[0].text
    need(t == b"int" or lang == "cpp" and t == b"std::string"
         or kind == "function_declarator" and t == b"void", _SHAPE)
    return {b"std::string":"text", b"int":"number", b"void":"void"}[t], fields[1] if len(fields)==2 else None


class NativeBook(Native):
    def signature(self, row):
        return self.read_signature(row, self.lang)

    @staticmethod
    def read_signature(row, lang):
        definition = row.type == "function_definition"
        tokens = parts(row)
        need((definition or row.type == "declaration") and len(tokens) >= 3
             and tokens[-1].type == ("compound_statement" if definition else ";"), _SHAPE)
        internal = tokens[0].type == "storage_class_specifier" and tokens[0].text == b"static"
        result, head = _native_type(tokens[int(internal):-1], "function_declarator", lang)
        fields = parts(head)
        need(len(fields) == 2 and fields[1].type == "parameter_list", _SHAPE)
        name, args = _name(fields[0]), children(fields[1])
        limit(len(args) <= 8)
        seq = parts(fields[1])
        if not args or len(args) == 1 and args[0].text == b"void":
            need(len(seq) == len(args) + 2 and (definition or args), _SHAPE)
            return name, internal, (result, ())
        need(len(seq) == len(args)*2 + 1 and seq[1:-1:2] == args
             and all(t.type == "," for t in seq[2:-1:2]), _SHAPE)
        kinds = []
        for p in args:
            need(p.type == "parameter_declaration", _SHAPE)
            typ, _ = _native_type(parts(p), "identifier", lang, unnamed=not definition)
            kinds.append(typ)
        return name, internal, (result, tuple(kinds))

    def resolve(self, owner, node, ids):
        name, args = call(node, self.lang)
        scope = self.visible[self.file_of(owner)]
        need(name in scope and name not in ids, "missing or shadowed scalar helper")
        key, offset = scope[name]
        need(offset < node.start_byte and key in self.bodies, "missing visible scalar definition")
        return self.bodies[key], name, args


def _signature(fn, lang, params):
    if lang in {"c","cpp"}:
        _, _, (result, kinds) = NativeBook.read_signature(fn, lang)
        need(result != "void" and len(params) == len(kinds), _SHAPE)
        return result, kinds
    result = fn.child_by_field_name({"go":"result","java":"type"}.get(lang, "return_type"))
    returns = _kind(result, lang)
    if lang in _TS:
        need([p.type for p in parts(fn)] == ["function","identifier","formal_parameters",
             "type_annotation","statement_block"] and fn.parent.type in ("program","export_statement"), _SHAPE)
    else:
        _header(fn, lang, scalar=result.text if result else None, exported=True)
    kinds = []
    for p in params:
        typ = p.parent.child_by_field_name("type")
        kinds.append(_kind(typ, lang))
        if typ:
            if lang == "go":
                need(children(p.parent) == [*p.parent.children_by_field_name("name"), typ], _SHAPE)
            elif lang == "java":
                need(parts(p.parent) == [typ, p], _SHAPE)
            else:
                need(children(p.parent) == [p, typ], _SHAPE)
        else:
            need(p.parent.type in ("parameters","formal_parameters"), _SHAPE)
    if lang == "rust" and returns == "text":
        need(kinds.count("text") == 1, "expected one borrowed string lifetime")
    return returns, kinds


class PythonBook(Python):
    def signature(self, stmt, result):
        params = parameters(stmt, "python")
        if result and result.text == b"None":
            _header(stmt, "python", procedure=True)
            for p in params:
                _kind(p.parent.child_by_field_name("type"), "python")
        else:
            _signature(stmt, "python", params)


class Links(ValueLinks):
    native_book = NativeBook
    python_book = PythonBook
    kind = "scalar"

    def body(self, fn):
        limit(fn.descendant_count <= 2048)
        params = parameters(fn, self.lang)
        limit(len(params) <= 8)
        result, kinds = _signature(fn, self.lang, params)
        rows = children(fn.child_by_field_name("body"))
        if self.lang == "go" and rows:
            need(len(rows) == 1 and rows[0].type == "statement_list", _SHAPE)
            rows = children(rows[0])
        need(rows, "missing scalar return")
        limit(len(rows) <= 48)
        for p in params:
            identifier(p, self.lang)
        return list(zip(params, kinds, strict=True)), rows[:-1], _return_expression(rows[-1], self.lang), result
