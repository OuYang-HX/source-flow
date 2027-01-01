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


def _pass_by_value(resolver, file, node, *, independent=None):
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
        _require(all(a.type in {"number_literal", "true", "false"} for a in args.named_children)
                 or independent is not None and independent(node), "unconfirmed argument passing")
        return
    _require(all(p.parent and p.parent.type=="parameter_declaration" and
                 p.parent.child_by_field_name("declarator")==p for p in target.params),
             "possible reference argument")


def _at_entry(owner, operand):
    """Observed operand reads before a C++ call in the outer statement list.

    A later reference write by this call cannot reach its own input in
    straight-line code. Reject nested control constructs and any jumps.
    All other calls, even in the selected operand, retain the old check.
    """
    if operand is None:
        return None
    if isinstance(operand, tuple):
        # Each queried argument is separately checked by the component
        # solver. Do not infer evaluation order with an unobserved writer.
        args = operand[0].parent
        if not args or args.type != "argument_list":
            return None
        parts = [n for n in args.named_children if not n.is_extra]
        if (not all(p.parent == args for p in operand)
                or any(p not in operand and p.type not in {"number_literal","true","false"} for p in parts)):
            return None
        call = args.parent
    else:
        args = operand.parent
        call = args.parent if args and args.type == "argument_list" and args.named_child_count == 1 else None
    if not call or call.type != "call_expression":
        return None
    stmt = call.parent
    if (stmt and stmt.type in {"expression_statement", "return_statement"}
            and stmt.parent == owner.child_by_field_name("body")):
        return call
    return None


def check(callers, file, unit, *, components=False, direct=False, read_before=None, independent=None,
          indexed=False, go_builders=()):
    """Admit ordinary top-level routines and local integral or boolean slots.

    A structural route records written components, not a retained run-time
    value. In particular, widening or narrowing on an edge is not undone.
    """
    owner = unit.node
    root = owner.parent
    _require(root and root.type in {"translation_unit", "source_file"} and
             not unit.bindings.issues, "expected simple native bindings")
    _require(root.named_child_count <= 1024, "native declaration limit exceeded")
    records = getattr(unit.bindings, "records", None) if components else None
    if unit.lang in {"c","cpp","rust"} and not records:
        _require(not any(n.type.startswith("preproc_") or n.type in {"attribute_item","inner_attribute_item"}
                         for n in root.named_children), "conditional native declarations")
    calls = 0
    entry = _at_entry(owner, read_before) if unit.lang == "cpp" else None
    excluded = _INDIRECT
    if records:
        excluded = excluded - {"field_expression"}
    elif indexed and components:
        excluded = excluded - ({"array_declarator", "subscript_expression"} if unit.lang in {"c", "cpp"}
                               else {"index_expression"})
    for node, scope in _walk(owner,4096):
        kind = node.type
        _require(scope == owner and kind not in excluded and not kind.startswith("preproc_"),
                 "indirect native storage")
        if kind == "unary_expression" and unit.lang == "go":
            _require(node.child_count and node.child(0).type not in {"&","*","<-"},
                     "indirect Go operand")
        if kind in {"type_qualifier","storage_class_specifier"}:
            _require(node.text==b"const" or node.parent==owner, "nonlocal or observable storage")
        if components and not direct and kind == "call_expression":
            raise Unresolved("expected an isolated native routine")
        if entry is not None:
            _require(kind not in {"goto_statement", "labeled_statement"}, "possible repeated call-entry read")
        if kind == "call_expression" and unit.lang == "cpp":
            calls += 1
            _require(calls <= 32, "native call limit exceeded")
            if node != entry:
                _pass_by_value(callers.resolver, file, node, independent=independent)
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
            if indexed and decl.parent.type == "array_declarator":
                # Only a declaration validated by the dedicated binding pass.
                continue
            hint, _ = _parts(decl, unit.lang)
            if hint is None or (unit.lang == "cpp" and hint.text == b"auto"):
                continue
            if unit.lang == "go" and decl in go_builders:
                # The accumulator solver checked this exact zero-value declaration.
                continue
            if records and records.layout(hint):
                continue
            if indexed and unit.lang in {"go", "rust"}:
                if hint.type == "array_type":
                    from .operand_cells import _number
                    size = hint.child_by_field_name("length")
                    _require(size and _number(size) is not None, "expected a fixed-size array")
                    hint = hint.child_by_field_name("element")
                elif unit.lang == "go" and hint.type == "slice_type":
                    hint = hint.child_by_field_name("element")
                elif unit.lang == "go" and hint.type == "map_type":
                    key = hint.child_by_field_name("key")
                    _require(key and key.text == b"string" and not query.declared(file, key).hint,
                             "expected ordinary Go string keys")
                    hint = hint.child_by_field_name("value")
                _require(hint is not None, "missing storage type")
            item = query.declared(file, hint)
            _require(not item.hint and _KINDS.get(item.token, "integer") in {"integer", "boolean", "string"},
                     "expected local scalar slots")
            continue
        item = query.binding(file,decl)
        _require(not item.hint and _KINDS.get(item.token,"integer") in {"integer","boolean"},
                 "expected integral and boolean local slots")
