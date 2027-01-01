"""Bounded same-file projection of direct scalar calls onto actual ticket reads."""
from collections import Counter
from keyword import iskeyword

from .callers import _span
from .name_checks import _ECMA, _TS, _check, _name
from .model import children
from .scalar import _parts as parts

_SHAPE = "expected a plain scalar parameter return"


def _one(node):
    items = children(node)
    _check(len(items) == 1, _SHAPE)
    return items[0]


def _number(node):
    return node and node.type == "type_annotation" and _one(node).text == b"number"


_JAVA_RESERVED = frozenset(b"""
    abstract assert boolean break byte case catch char class const continue default do double else
    enum extends final finally float for goto if implements import instanceof int interface long native
    new package private protected public return short static strictfp super switch synchronized this
    throw throws transient try void volatile while true false null _
""".split())


# Ordinary, unescaped identifiers. Keep contextual words such as C++ final,
# TypeScript number and Rust union available as scalar names.
_C_COMMON = frozenset(b"""
    auto break case char const continue default do double else enum extern float for goto if
    inline int long register return short signed sizeof static struct switch typedef union
    unsigned void volatile while
""".split())
_C_RESERVED = _C_COMMON | frozenset(b"""
    restrict _Alignas _Alignof _Atomic _Bool _Complex _Generic _Imaginary _Noreturn
    _Static_assert _Thread_local
""".split())
_CPP_RESERVED = _C_COMMON | frozenset(b"""
    alignas alignof and and_eq asm bitand bitor bool catch char8_t char16_t char32_t class
    compl concept consteval constexpr constinit const_cast co_await co_return co_yield
    decltype delete dynamic_cast explicit export false friend mutable namespace new noexcept
    not not_eq nullptr operator or or_eq private protected public reinterpret_cast requires
    static_assert static_cast template this thread_local throw true try typeid typename
    using virtual wchar_t xor xor_eq
""".split())
_ECMA_RESERVED = frozenset(b"""
    break case catch class const continue debugger default delete do else enum export extends
    false finally for function if import in instanceof new null return super switch this throw
    true try typeof var void while with
""".split())
_GO_RESERVED = frozenset(b"""
    _ break case chan const continue default defer else fallthrough for func go goto if import
    interface map package range return select struct switch type var
""".split())
_RUST_RESERVED = frozenset(b"""
    _ as async await break const continue crate dyn else enum extern false fn for if impl in
    let loop match mod move mut pub ref return self Self static struct super trait true type
    unsafe use where while abstract become box do final macro override priv typeof unsized
    virtual yield try
""".split())
_RESERVED = {
    "c": _C_RESERVED, "cpp": _CPP_RESERVED, "java": _JAVA_RESERVED,
    "go": _GO_RESERVED, "rust": _RUST_RESERVED,
    **dict.fromkeys(_ECMA, _ECMA_RESERVED | {b"arguments", b"eval"}),
}


def _binding(key, lang):
    # Identifier tokens alone do not establish that a binding is legal.
    if lang == "python":
        _check(key != b"__debug__" and not iskeyword(key.decode("ascii")), _SHAPE)
    else:
        _check(lang in _RESERVED and key not in _RESERVED[lang], _SHAPE)


def _header(fn, lang, *, procedure=False, scalar=None, instance=False, exported=False):
    """Validate the containing scope and return type independently of parameter types."""
    body = fn.child_by_field_name("body")
    expected = b"void" if procedure else (scalar or b"int")
    name = fn.child_by_field_name("name")
    result = fn.child_by_field_name("return_type")
    formals = fn.child_by_field_name("parameters")
    if lang in {"c", "cpp"}:
        decl = fn.child_by_field_name("declarator")
        typ = fn.child_by_field_name("type")
        fields = children(fn)
        if fields[0].type == "storage_class_specifier" and fields[0].text == b"static":
            fields = fields[1:]
        _check(fn.parent.type == "translation_unit" and fields == [typ, decl, body]
               and typ and typ.text == expected and decl.type == "function_declarator", _SHAPE)
        name = decl.child_by_field_name("declarator")
        formals = decl.child_by_field_name("parameters")
        _check(children(decl) == [name, formals], _SHAPE)
    elif lang == "java":
        mods = fn.child(0)
        prefix = [mods] if mods.type=="modifiers" else []
        modifiers = [c.type for c in parts(mods)] if prefix else []
        unique = set(modifiers)
        access = {"public", "private", "protected"}
        typ = fn.child_by_field_name("type")
        _check(fn.type == "method_declaration" and fn.parent.type == "class_body"
               and fn.parent.parent.parent.type == "program" and ("static" in unique) != instance
               and unique <= access | {"static", "final"}
               and len(unique) == len(modifiers) and len(unique & access) <= 1
               and children(fn) == [*prefix, typ, name, formals, body] and typ and typ.text == expected, _SHAPE)
    elif lang == "go":
        result = fn.child_by_field_name("result")
        _check(fn.parent.type == "source_file"
               and (result is None if procedure else result and result.text == expected)
               and children(fn) == ([name, formals, body] if procedure else [name, formals, result, body]), _SHAPE)
    elif lang == "rust":
        fields = children(fn)
        if fields[0].type == "visibility_modifier" and fields[0].text == b"pub":
            fields = fields[1:]
        _check(fn.parent.type == "source_file"
               and (result is None if procedure else result and result.text == (scalar or b"i32"))
               and fields == ([name, formals, body] if procedure else [name, formals, result, body]), _SHAPE)
    elif lang == "python":
        _check(fn.parent.type == "module" and (not result or result.text == (b"None" if procedure else (scalar or b"int"))), _SHAPE)
    else:
        parent = fn.parent
        if exported and parent.type == "export_statement":
            fields = parts(parent)
            _check(len(fields) == 2 and fields[0].type == "export" and fields[1] == fn, _SHAPE)
            parent = parent.parent
        _check(lang in _ECMA and fn.type == "function_declaration" and parent.type == "program", _SHAPE)
        if lang in _TS:
            _check(result and _one(result).text == b"void" if procedure else _number(result), _SHAPE)
        else:
            _check(result is None, _SHAPE)
    _binding(_name(name), lang)
    return body, formals


def _signature(fn, lang, params, *, procedure=False, instance=False, exported=False):
    """DirectCalls already checked positional formals, arity and unique names."""
    body, formals = _header(fn, lang, procedure=procedure, instance=instance, exported=exported)
    for p in params:
        _binding(_name(p), lang)
        if p.parent == formals:
            _check(lang in {"python", "javascript"}, _SHAPE)
            continue
        decl = p.parent
        typ = decl.child_by_field_name("type")
        _check(decl.parent == formals and typ, _SHAPE)
        if lang in _TS:
            _check(_number(typ) and parts(decl) == [p, typ], _SHAPE)
        elif lang == "go":
            _check(typ.text == b"int" and children(decl) == decl.children_by_field_name("name") + [typ], _SHAPE)
        elif lang in {"python", "rust"}:
            _check(typ.text == (b"int" if lang == "python" else b"i32")
                   and children(decl) == [p, typ], _SHAPE)
        else:
            _check(typ.text == b"int" and parts(decl) == [typ, p], _SHAPE)
    return body


def _return_value(target, lang):
    statement = _one(_signature(target.unit, lang, target.params))
    if lang == "go" and statement.type == "statement_list":
        statement = _one(statement)
    return _return_expression(statement, lang)


def _return_expression(statement, lang):
    if lang == "rust":
        if statement.type == "expression_statement":
            statement = _one(statement)
            _check(statement.type == "return_expression", _SHAPE)
        value = _one(statement) if statement.type == "return_expression" else statement
    else:
        _check(statement.type == "return_statement", _SHAPE)
        value = _one(statement)
        if lang == "go":
            value = _one(value)
        if lang in _ECMA:
            gap = statement.text[:value.start_byte - statement.start_byte]
            _check(not any(c in gap for c in (b"\n", b"\r", b"\xe2\x80\xa8", b"\xe2\x80\xa9")), _SHAPE)
    return value


def _selection(target, lang):
    key = _name(_return_value(target, lang))
    names = [p.text for p in target.params]
    _check(key in names, _SHAPE)
    return names.index(key)


class Projections:
    """One budget per query. Only the selected argument index is path independent."""

    def __init__(self, flow, file, unit, names):
        self.flow, self.file, self.unit, self.names = flow, file, unit, names
        self.remaining, self.calls = 8192, 16
        self.declarations = None
        self.checked_names = False

    def _unique(self, key, lang, scope):
        # A typed Java resolver may have disambiguated an overload. The
        # projection contract requires uniqueness even in that case.
        if self.declarations is None:
            kind = {"java": "method_declaration", "python": "function_definition"}.get(
                lang, "function_declaration")
            members = children(scope)
            if lang != "java":
                _check(all(c.type == kind for c in members), _SHAPE)
            self.declarations = Counter(c.child_by_field_name("name").text
                                        for c in members if c.type == kind)
        _check(self.declarations[key] == 1 and (lang != "python" or b"int" not in self.declarations), _SHAPE)

    def _target(self, call, names):
        self.calls -= 1
        _check(self.calls >= 0, "ticket return call limit exceeded")
        fn = call.child_by_field_name("function") or call.child_by_field_name("name")
        key = _name(fn)
        _check(key not in names and children(call) == [fn, call.child_by_field_name("arguments")], _SHAPE)
        target = self.flow.resolver.resolve(self.file, call)
        self.remaining -= call.descendant_count + target.unit.descendant_count
        _check(self.remaining >= 0, "ticket return work limit exceeded")
        _check(target.file == self.file and 1 <= len(target.arguments) <= 8, _SHAPE)
        lang = self.unit.lang
        if not self.checked_names:
            for local in self.names:
                _binding(local, lang)
            self.checked_names = True
        if lang == "go":
            self.flow.resolver.types._go_builtin(self.file, "int")
        if lang == "java":
            owner = self.unit.node.parent
            _check(target.unit.parent == owner, _SHAPE)
            self._unique(key, lang, owner)
        elif lang == "python" or lang in _ECMA:
            self._unique(key, lang, self.flow.ev.root_of(self.file))
        return target

    def _link(self, call, target, index):
        return dict(kind="parameter-argument", callerFile=self.file, calleeFile=target.file,
                    callByteOffset=_span(call), calleeByteOffset=_span(target.unit),
                    parameterIndex=index, parameterByteOffset=_span(target.params[index]),
                    argumentByteOffset=_span(target.arguments[index]))

    def resolve(self, call):
        target = self._target(call, self.names)
        i = _selection(target, self.unit.lang)
        return target.arguments, i, self._link(call, target, i)


class Forwarding(Projections):
    """Follow single-return frames without mixing arguments from distinct calls."""

    def _trace(self, call, names, active):
        _check(len(active) < 6, "ticket return depth limit exceeded")
        target = self._target(call, names)
        _check(target.unit not in active, "recursive ticket forwarding")
        value = _return_value(target, self.unit.lang)
        formals = [p.text for p in target.params]
        links = []
        if value.type in {"call", "method_invocation", "call_expression"}:
            # All arguments, including discarded ones, must be plain reads
            # of this frame's parameters. Never assume an unused call is pure.
            child, index, links = self._trace(value, formals, active + (target.unit,))
            _check(all(_name(arg) in formals for arg in child.arguments), _SHAPE)
            selected = child.arguments[index]
        else:
            selected = value
        key = _name(selected)
        _check(key in formals, _SHAPE)
        i = formals.index(key)
        link = self._link(call, target, i)
        link["returnedByteOffset"] = _span(selected)
        return target, i, [link, *links]

    def resolve(self, call):
        target, i, links = self._trace(call, self.names, ())
        first, *inner = links
        first["forwarded"] = inner
        return target.arguments, i, first
