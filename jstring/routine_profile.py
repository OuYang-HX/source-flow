"""One opt-in pass over the selected routine. No problem identifiers or source spellings are returned."""
from collections import Counter

from .decision_errors import Exhausted, Unsupported
from .guards import _strip
from .model import children
from .structure import position

GROUPS = ("all", "control", "switches", "exceptions", "comparisons", "calls", "results", "snapshot-results")
_BOUNDARIES = {"class_declaration", "enum_declaration", "interface_declaration", "annotation_type_declaration",
               "record_declaration", "class_body", "lambda_expression", "method_declaration",
               "constructor_declaration", "compact_constructor_declaration"}
_CONTROLS = {"if_statement", "while_statement", "do_statement", "for_statement", "enhanced_for_statement"}
_EXCEPTION = {"catch_clause", "throw_statement", "throws", "return_statement"}


def unknown(reason):
    return dict(kind="routine-profile", complete=False, status="unsupported", events=[], counts={},
                reasons=[reason], assumptions=[])


def _arms(node, emit):
    roles = ("consequence", "alternative") if node.type == "if_statement" else ("body",)
    for key in roles:
        arm = node.child_by_field_name(key)
        if arm and arm.type not in ("block", "empty_statement", ";"):
            if key != "alternative" or arm.type != "if_statement":
                emit("unbraced", arm, node)


def _events(root, group, owners=None, file=None):
    from .exception_structure import inspect_exception
    from .routine_comparisons import Comparisons
    from .switch_completion import inspect_switch

    out = []
    comparisons = Comparisons() if group in ("all", "comparisons") else None
    flow, switches = group in ("all", "control"), group in ("all", "switches")
    results = None
    if group == "results":
        from .result_shapes import JavaResults
        results = JavaResults(root)
    if group == "snapshot-results":
        from .result_consensus import ConsensusResults
        if owners is None or file is None:
            raise Unsupported("the selected Java snapshot is required")
        results = ConsensusResults(owners, file, root)
    calls = group in ("all", "calls") or results is not None
    handlers = group in ("all", "exceptions")

    def emit(tag, node, *support):
        if len(out) >= 256:
            raise Exhausted("routine profile event limit exceeded")
        out.append(dict(tag=tag, site=position(node), support=[position(p) for p in support]))

    stack = [(root, None, 0)]
    while stack:
        node, enclosing_test, depth = stack.pop()
        kind = node.type
        if node != root and kind in _BOUNDARIES:
            continue
        if depth > 64:
            raise Exhausted("routine profile depth limit exceeded")
        if handlers and kind in _EXCEPTION:
            inspect_exception(node, emit)
        if switches and kind in ("switch_expression", "switch_statement"):
            inspect_switch(node, emit)
        if comparisons is not None:
            if kind in ("formal_parameter", "variable_declarator"):
                comparisons.declare(node)
            elif kind in ("binary_expression", "method_invocation"):
                comparisons.observe(node, emit)
        if calls and kind == "expression_statement":
            items = children(node)
            if len(items) == 1 and items[0].type == "method_invocation":
                if results is None:
                    emit("discardedCall", items[0])
                else:
                    reason = None
                    if group == "snapshot-results":
                        shape, support, reason = results.classify(items[0])
                    else:
                        shape, support = results.classify(items[0])
                    tag = {"value":"discardedValue", "void":"voidCall", "unknown":"unknownResult"}[shape]
                    emit(tag, items[0], *support)
                    if group == "snapshot-results":
                        if reason:
                            out[-1]["reason"] = reason
                        for site, hint in zip(out[-1]["support"], support, strict=True):
                            site.update(file=owners.file_of(hint.parent.parent.parent),
                                        shape="void" if hint.type == "void_type" else "value")
        test = None
        if flow:
            if kind in _CONTROLS:
                _arms(node, emit)
            if kind in _CONTROLS or kind == "ternary_expression":
                test = node.child_by_field_name("condition")
                if test:
                    emit("condition", _strip(test), node)
            if enclosing_test and kind == "assignment_expression":
                emit("assignmentTest", node, enclosing_test)
        for child in reversed(children(node)):
            stack.append((child, test if test and child == test else enclosing_test, depth+1))
    return out


def describe(node, lang, *, group, owners=None, file=None):
    try:
        if (lang != "java" or node.type not in ("method_declaration", "constructor_declaration")
                or node.has_error or not node.child_by_field_name("body")):
            raise Unsupported("expected a complete Java method or constructor with a body")
        if node.descendant_count > 8192 or node.end_byte-node.start_byte > 262144:
            raise Exhausted("routine profile syntax limit exceeded")
        events = _events(node, group, owners, file)
        extra = (["closed well-typed single Java file, ordinary top-level classes and explicit return types",
                  "no implicit overload candidates or generated methods"] if group == "results" else [])
        if group == "snapshot-results":
            extra = ["well-typed Java with all competing type and method declarations supplied",
                     "ordinary top-level classes and explicit superclasses only, no implicit competing root methods",
                     "agreement across fixed-arity candidates, no ranking of argument conversions"]
        return dict(kind="routine-profile", complete=True, status="solved", reasons=[], group=group,
                    site=position(node), events=events, counts=dict(Counter(e["tag"] for e in events)),
                    assumptions=["ordinary Java syntax, declaration spelling only, no class-path lookup",
                                 "statement shapes excluding nested types and lambdas",
                                 "no inference of author intent, run-time reachability or effects", *extra])
    except (Exhausted, Unsupported) as exc:
        return dict(unknown(str(exc)), status=exc.reason.value)
