"""Syntactic inputs and virtual slots of ordinary C++ class declarations."""
from . import destructor_dispatch as dt
from .arguments import _at
from .decision_errors import Unsupported
from .model import children
from .predicates import parts


def _need(ok, reason="unsupported C++ class member"):
    if not ok:
        raise Unsupported(reason)


def header(node):
    seq = parts(node)
    _need(node.type in dt._RECORDS and len(seq)>=3 and seq[1].type=="type_identifier"
          and seq[-1].type=="field_declaration_list", "expected a complete class or struct")
    name = dt._name(seq[1])
    middle = seq[2:-1]
    final = bool(middle and middle[0].type=="virtual_specifier" and middle[0].text==b"final")
    if final:
        middle = middle[1:]
    bases = []
    if middle:
        _need(dt._kinds(middle)==["base_class_clause"], "unsupported base list")
        clause = parts(middle[0])
        _need(clause[0].type==":")
        i = 1
        while i<len(clause):
            if clause[i].type=="access_specifier":
                dt._access(clause[i])
                i += 1
            _need(i<len(clause) and clause[i].type=="type_identifier", "expected a simple base name")
            bases.append(dt._name(clause[i]))
            i += 1
            if i<len(clause):
                _need(clause[i].type=="," and i+1<len(clause), "unsupported base list")
                i += 1
    return name, bases, final


def _method(member, seq, slots, names):
    # Zero-argument slots only. Avoid conflating overloads or cv-qualified signatures.
    pure = dt._kinds(seq[-3:])==["=","number_literal",";"] and seq[-2].text==b"0"
    _need(pure or seq[-1].type in (";","compound_statement"))
    head = seq[:-3] if pure else seq[:-1]
    _need(dt._kinds(head) in (["primitive_type","function_declarator"],
                              ["virtual","primitive_type","function_declarator"])
          and head[-2].text==b"void")
    sig = parts(head[-1])
    _need(len(sig)>=2 and sig[0].type=="field_identifier" and sig[1].type=="parameter_list"
          and not children(sig[1]))
    key = dt._name(sig[0])
    _need(key not in names, "duplicate member or overload")
    names.add(key)
    flags = {v.text for v in sig[2:]}
    _need(len(flags)==len(sig)-2 and flags<={b"override",b"final"}
          and all(v.type=="virtual_specifier" for v in sig[2:]))
    return [slots.setdefault(key,len(slots)),len(head)==3,pure,b"override" in flags,b"final" in flags]


def members(file, node, owner, slots):
    access = "private" if node.type=="class_specifier" else "public"
    found = None
    names, methods = {owner}, []
    for member in children(node.child_by_field_name("body")):
        if member.type=="access_specifier":
            access = dt._access(member)
            continue
        _need(member.type in {"function_definition","field_declaration","declaration"})
        seq = parts(member)
        decl = member.child_by_field_name("declarator")
        _need(decl is not None)
        if decl.type=="field_identifier":
            _need(dt._kinds(seq) in (["primitive_type","field_identifier",";"],
                                     ["primitive_type","field_identifier","=","number_literal",";"])
                  and seq[0].text!=b"void" and dt._name(decl) not in names)
            names.add(decl.text)
            continue
        _need(decl.type=="function_declarator")
        first = decl.child_by_field_name("declarator")
        _need(first is not None)
        if first.type=="destructor_name":
            _need(found is None, "multiple destructor declarations")
            info = dt._function(member,seq,owner,names)
            found = dict(info,access=access,site=_at(file,member))
        elif first.type=="identifier":
            _need(first.text==owner and dt._kinds(seq)==["function_declarator","default_method_clause"]
                  and dt._kinds(parts(decl))==["identifier","parameter_list"]
                  and not children(parts(decl)[1]), "unsupported constructor")
        else:
            methods.append(_method(member,seq,slots,names))
    return dict(methods=methods,destructor=found or dict(form="implicit",site=None,access="public",
                writtenVirtual=False,writtenOverride=False,writtenFinal=False))


def derive(row, parents):
    """Propagate inherited virtual slots and outstanding pure declarations."""
    virtual, pure, final = set(), set(), set()
    for state in parents:
        virtual.update(state["virtual"])
        pure.update(state["pure"])
        final.update(state["final"])
    d = row["destructor"]
    inherited = any(state["virtualDestructor"] for state in parents)
    vd = d["writtenVirtual"] or inherited
    _need(not any(state["finalDestructor"] for state in parents)
          and (not d["writtenOverride"] or inherited) and (not d["writtenFinal"] or vd),
          "unconfirmed destructor override")
    for slot,written,abstract,override,sealed in row["methods"]:
        _need(slot not in final and (not override or slot in virtual), "unconfirmed method override")
        if written:
            virtual.add(slot)
        _need(not (sealed or abstract) or slot in virtual, "expected a virtual method")
        if sealed:
            final.add(slot)
        if abstract:
            pure.add(slot)
        else:
            pure.discard(slot)
    return dict(virtual=virtual,pure=pure,final=final,virtualDestructor=vd,
                finalDestructor=d["writtenFinal"])


def values(row, state, parents):
    access = row["destructor"]["access"]
    vd = state["virtualDestructor"]
    poly = vd or bool(state["virtual"])
    issue = "none"
    if poly and not row["classFinal"]:
        if access=="private":
            issue = "private"
        elif access=="protected" and vd:
            issue = "protected-virtual"
        elif access=="public" and not vd:
            issue = "public-nonvirtual"
    return dict(virtualDestructor=vd,polymorphic=poly,abstract=bool(state["pure"]),diagnostic=issue,
                concreteBases=sum(not p["pure"] for p in parents))
