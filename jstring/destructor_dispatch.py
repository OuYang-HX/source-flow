"""C++23 destructor declarations along a bounded, file-local class chain."""
from __future__ import annotations

from tree_sitter import Node

from .copy_members import _FUNDAMENTAL, _NAME, _RECORDS, _parts
from .structure import position


_LIMIT = "destructor declaration budget exceeded"
_RECORD = "expected file-scope C++ classes with at most one ordinary base"
_MEMBER = "unsupported member in destructor chain"
_DTOR = "unconfirmed destructor declaration"
# Restrict contextual spellings as well as keywords. A parsed identifier
# alone does not establish that it is an ordinary class/member name.
_RESERVED = frozenset(b"""
    alignas alignof and and_eq asm auto bitand bitor bool break case catch char char8_t char16_t char32_t
    class compl concept const consteval constexpr constinit const_cast continue co_await co_return co_yield
    decltype default delete do double dynamic_cast else enum explicit export extern false final float for
    friend goto if import inline int long module mutable namespace new noexcept not not_eq nullptr operator
    or or_eq override private protected public register reinterpret_cast requires return short signed sizeof
    static static_assert static_cast struct switch template this thread_local throw true try typedef typeid
    typename union unsigned using virtual void volatile wchar_t while xor xor_eq
""".split())


class _Unknown(ValueError):
    pass


def _need(condition, reason=_MEMBER):
    if not condition:
        raise _Unknown(reason)


def _name(node):
    text = node.text
    _need(_NAME.fullmatch(text) and not text.startswith(b"_") and b"__" not in text and text not in _RESERVED,
          "unsupported C++ identifier")
    return text


def _at(file, node):
    return dict(file=file, **position(node)) if node is not None else None


def _kinds(parts):
    return [n.type for n in parts]


def _access(item):
    _need(item.type == "access_specifier" and item.text in {b"private", b"protected", b"public"})
    return item.text.decode("ascii")


def _header(record):
    parts = _parts(record)
    _need(len(parts) >= 3 and parts[0].type in {"class", "struct"} and parts[1].type == "type_identifier"
          and parts[-1].type == "field_declaration_list", _RECORD)
    head = parts[2:-1]
    final = bool(head and head[0].type == "virtual_specifier" and head[0].text == b"final")
    if final:
        head = head[1:]
    base = None
    if head:
        _need(_kinds(head) == ["base_class_clause"], _RECORD)
        clause = _parts(head[0])
        _need(_kinds(clause) in ([":", "type_identifier"], [":", "access_specifier", "type_identifier"]),
              _RECORD)
        if len(clause) == 3:
            _access(clause[1])
        base = clause[-1]
    return parts[1], base, final, parts[-1]


def _function(member, parts, owner, names):
    """Accept only complete declarators, including unnamed punctuation."""
    _need(len(parts) >= 2 and parts[-2].type == "function_declarator")
    prefix, fn, tail = parts[:-2], parts[-2], parts[-1]
    if member.type == "function_definition":
        if tail.type == "default_method_clause":
            _need(_kinds(_parts(tail)) == ["=", "default", ";"], _DTOR)
            form = "defaulted"
        else:
            _need(tail.type == "compound_statement" and _kinds(_parts(tail)) == ["{", "}"])
            form = "body"
    else:
        _need(member.type in {"field_declaration", "declaration"} and tail.type == ";")
        form = "declared"
    signature = _parts(fn)
    _need(len(signature) >= 2 and signature[1].type == "parameter_list")
    name, params, rest = signature[0], _parts(signature[1]), signature[2:]
    if _kinds(params) == ["(", "parameter_declaration", ")"]:
        arg = _parts(params[1])
        _need(_kinds(arg) == ["primitive_type"] and arg[0].text == b"void")
    else:
        _need(_kinds(params) == ["(", ")"], "expected an empty parameter list")

    if name.type != "destructor_name":
        # A virtual ordinary member does not make the destructor virtual.
        _need(name.type == "field_identifier" and form in {"declared", "body"}
              and _kinds(prefix) in (["primitive_type"], ["virtual", "primitive_type"])
              and prefix[-1].text == b"void" and (not rest or _kinds(rest) == ["type_qualifier"]
                                                  and rest[0].text == b"const"))
        ident = _name(name)
        _need(ident not in names)
        names.add(ident)
        return None

    tokens = _parts(name)
    _need(_kinds(tokens) == ["~", "identifier"] and tokens[1].text == owner, _DTOR)
    words = [n.text for n in prefix]
    _need(len(set(words)) == len(words) and set(words) <= {b"virtual", b"inline"}, _DTOR)
    if rest and rest[0].type == "noexcept":
        _need(_kinds(_parts(rest[0])) in (["noexcept"], ["noexcept", "(", "true", ")"]),
              "unsupported destructor exception specification")
        rest = rest[1:]
    flags = {n.text for n in rest}
    _need(all(n.type == "virtual_specifier" for n in rest) and len(flags) == len(rest)
          and flags <= {b"override", b"final"}, _DTOR)
    return dict(form=form, writtenVirtual=b"virtual" in words, writtenOverride=b"override" in flags,
                writtenFinal=b"final" in flags)


def _declaration(file, owner, body, access):
    parts = _parts(body)
    _need(len(parts) >= 2 and parts[0].type == "{" and parts[-1].type == "}")
    found, names = None, {owner}
    i, count = 1, 0
    while i < len(parts) - 1:
        member = parts[i]
        i += 1
        if member.type == ";":
            continue
        if member.type == "access_specifier":
            _need(parts[i].type == ":")
            access = _access(member)
            i += 1
            continue
        count += 1
        _need(count <= 64, _LIMIT)
        fields = _parts(member)
        if member.type == "field_declaration" and _kinds(fields) == ["primitive_type", "field_identifier", ";"]:
            ident = _name(fields[1])
            _need(ident not in names and fields[0].text in _FUNDAMENTAL and fields[0].text != b"void")
            names.add(ident)
            continue
        props = _function(member, fields, owner, names)
        if props is not None:
            _need(found is None, "multiple destructor declarations")
            found = dict(props, destructor=_at(file, member), access=access)
    # An implicit destructor is public even in a class ending in private:.
    return found or dict(form="implicit", destructor=None, access="public",
                         writtenVirtual=False, writtenOverride=False, writtenFinal=False)


def _chain(root, file, selected):
    definitions = {}
    parts = _parts(root)
    _need(len(parts) % 2 == 0, _RECORD)
    _need(len(parts) <= 64, _LIMIT)
    target = None
    for i in range(0, len(parts), 2):
        record = parts[i]
        _need(record.type in _RECORDS and parts[i + 1].type == ";", _RECORD)
        name, base, final, body = _header(record)
        owner = _name(name)
        _need(owner not in definitions, "duplicate class definition")
        previous = ()
        if base is not None:
            previous = definitions.get(_name(base))
            _need(previous, "unresolved prior base definition")
            parent = previous[-1]
            _need(not parent["classFinal"] and not parent["writtenFinal"], "final base class or destructor")
            _need(parent["access"] != "private", "inaccessible base destructor")
        _need(len(previous) < 16, _LIMIT)
        access = "public" if record.type == "struct_specifier" else "private"
        props = _declaration(file, owner, body, access)
        # Corresponding destructors override a virtual base destructor even
        # when the derived declaration is implicit or repeats no keyword.
        overrides = bool(previous and previous[-1]["status"] == "virtual")
        virtual = overrides or props["writtenVirtual"]
        _need(not props["writtenOverride"] or overrides, "override without a virtual base destructor")
        _need(not props["writtenFinal"] or virtual, "final on a nonvirtual destructor")
        row = dict(props, classFinal=final, overrides=overrides, status="virtual" if virtual else "nonvirtual",
                   declaration=_at(file, name), base=_at(file, base))
        definitions[owner] = previous + (row,)
        if selected in (record, name):
            target = definitions[owner]
    _need(target, "select a top-level class definition or its declared name")
    return list(target)


def describe(flow, file, node, unit):
    """Report the selected declaration and the chain establishing virtuality."""
    location = position(node) if isinstance(node, Node) else dict(line=None, byteOffset=None)
    try:
        _need(type(file) is str and 0 < len(file) <= 512 and isinstance(node, Node)
              and node.type in _RECORDS | {"type_identifier"}, _RECORD)
        ev = flow.ev
        root = ev.root_of(file)
        _need(root and root.type == "translation_unit" and not root.has_error
              and getattr(unit, "node", None) == root and unit.lang == ev.language_of(file) == "cpp",
              "expected a C++ translation unit")
        data = ev._data[file]
        _need(len(data) <= 32768 and root.descendant_count <= 4096, _LIMIT)
        _need(ev.exact_node(file, *node.byte_range) == node, "class selection outside snapshot")
        _need(not any(token in data for token in (b"#", b"%:", b"??", b"\\", b"\0")),
              "preprocessing or escaped syntax outside declaration model")
        chain = _chain(root, file, node)
        props = {k: v for k, v in chain[-1].items() if k not in {"declaration", "base", "destructor"}}
        return dict(kind="destructor-dispatch", **location, **props, complete=True, reasons=[], chain=chain,
                    assumptions=["C++23 class declaration rules", "standalone file without external preprocessing",
                                 "ordinary declarations without object-use or linkage assumptions"])
    except _Unknown as exc:
        return dict(kind="destructor-dispatch", **location, complete=False, status="unknown", reasons=[str(exc)],
                    assumptions=[], chain=[], form=None, access=None, writtenVirtual=None, writtenOverride=None,
                    writtenFinal=None, classFinal=None, overrides=None)
