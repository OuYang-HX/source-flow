"""Eligibility for native positional paths. No pointer, lifetime or alias inference."""
from .direct_calls import IndexLimit, Unresolved, _require
from .structure import _walk
from .type_facts import TypeFacts, _Inference, _KINDS

_INDIRECT = frozenset({
    "pointer_declarator", "pointer_expression", "pointer_type", "reference_declarator",
    "reference_expression", "reference_type", "address_of_expression",
    "array_declarator", "function_pointer", "lambda_expression", "closure_expression",
    "func_literal", "go_statement", "defer_statement", "macro_invocation", "unsafe_block",
    "attribute_item", "inner_attribute_item", "gnu_asm_expression", "asm_statement",
    "range_clause", "receive_statement", "type_definition", "using_declaration",
    "conditional_declaration", "field_expression", "index_expression", "subscript_expression",
})


def _pass_by_value(resolver, file, node):
    """C++ can hand a local to a writer without spelling an address at the call."""
    args = node.child_by_field_name("arguments")
    if not args or not args.named_child_count:
        return
    try:
        target = resolver.resolve(file,node)
    except IndexLimit:
        raise
    except Unresolved:
        # A call on plain numeric literals cannot acquire a local reference.
        _require(all(a.type in {"number_literal", "true", "false"} for a in args.named_children),
                 "unconfirmed argument passing")
        return
    _require(all(p.parent and p.parent.type=="parameter_declaration" and
                 p.parent.child_by_field_name("declarator")==p for p in target.params),
             "possible reference argument")


def check(callers, file, unit, *, components=False, direct=False):
    """Admit ordinary top-level routines and local integral or boolean slots.

    A structural route records written components, not a retained run-time
    value. In particular, widening or narrowing on an edge is not undone.
    """
    owner = unit.node
    root = owner.parent
    _require(root and root.type in {"translation_unit", "source_file"} and
             not unit.bindings.issues, "expected simple native bindings")
    _require(root.named_child_count <= 1024, "native declaration limit exceeded")
    if unit.lang in {"c","cpp","rust"}:
        _require(not any(n.type.startswith("preproc_") or n.type in {"attribute_item","inner_attribute_item"}
                         for n in root.named_children), "conditional native declarations")
    calls = 0
    for node, scope in _walk(owner,4096):
        kind = node.type
        _require(scope == owner and kind not in _INDIRECT and not kind.startswith("preproc_"),
                 "indirect native storage")
        if kind == "unary_expression" and unit.lang == "go":
            _require(node.child_count and node.child(0).type not in {"&","*","<-"},
                     "indirect Go operand")
        if kind in {"type_qualifier","storage_class_specifier"}:
            _require(node.text==b"const" or node.parent==owner, "nonlocal or observable storage")
        if components and not direct and kind == "call_expression":
            raise Unresolved("expected an isolated native routine")
        if kind == "call_expression" and unit.lang == "cpp":
            calls += 1
            _require(calls <= 32, "native call limit exceeded")
            _pass_by_value(callers.resolver,file,node)
    types = getattr(callers.resolver, "types", None)
    if types is None:
        types = TypeFacts(callers.ev, callers.resolver, unit_for=callers.unit_for)
    query = _Inference(types)
    for decl,_,_,_ in unit.bindings.locals_in_order():
        if components:
            # No width or conversion is inferred in a local component graph.
            # Unannotated locals are followed to their written data leaves;
            # explicit types must still identify ordinary scalar storage.
            from .type_facts import _parts
            hint, _ = _parts(decl, unit.lang)
            if hint is None or (unit.lang == "cpp" and hint.text == b"auto"):
                continue
            item = query.declared(file, hint)
            _require(not item.hint and _KINDS.get(item.token, "integer") in {"integer", "boolean", "string"},
                     "expected local scalar slots")
            continue
        item = query.binding(file,decl)
        _require(not item.hint and _KINDS.get(item.token,"integer") in {"integer","boolean"},
                 "expected integral and boolean local slots")
