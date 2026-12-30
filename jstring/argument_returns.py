"""Opt-in same-file selector edges. Never enumerate callers of a selector."""
from collections import Counter

from .argument_sources import ArgumentSources, _LANGUAGES, _Limit, _Query, _at, _result
from .direct_calls import Unresolved
from .event_order import _Unknown
from .guarded_events import _ECMA, _check, _name
from .model import children
from .structure import FUNCTIONS, _walk
from .ticket_returns import _binding, _one, _selection

_SHAPE = "expected a unique direct scalar parameter return"
_ACTUAL = "expected assigned local reads or small integer arguments"


def describe(callers, file, node, unit):
    if (len(file) > 1024 or unit.lang not in _LANGUAGES or node.type != "identifier"
            or node.has_error or unit.node.type not in FUNCTIONS):
        return _result([], ["expected a formal or local read in this snapshot"])
    # Do not populate or borrow ordinary argument report caches.
    query = _Query(ArgumentSources(callers), returns=True)
    report = query.run(file, node, unit)
    report["limitations"][-1] = "no heap or control dependence; same-file scalar parameter returns only"
    return report


def _scope(query, file, unit, target, key):
    lang = unit.lang
    if lang == "go":
        query.callers.resolver.types._go_builtin(file, "int")
    if lang not in _ECMA | {"python", "java", "rust"}:
        return  # DirectCalls already required a unique native definition.
    scope = target.unit.parent
    if lang == "java":
        _check(scope == unit.node.parent, _SHAPE)
    else:
        _check(scope == query.callers.ev.root_of(file), _SHAPE)
    if scope not in query.return_scopes:
        kind = {"java": "method_declaration", "python": "function_definition",
                "rust": "function_item"}.get(lang, "function_declaration")
        query.spend(scope.descendant_count if lang in _ECMA | {"python"} else scope.child_count)
        members = children(scope)
        _check(lang == "java" or all(c.type == kind for c in members), _SHAPE)
        names = Counter(_name(c.child_by_field_name("name")) for c in members if c.type == kind)
        if lang == "python":
            _check(b"int" not in names, _SHAPE)
        if lang in _ECMA | {"python"}:
            # Even a sibling can change a module binding. Restrict module
            # writes without assuming the sibling is or is not invoked.
            for n, _ in _walk(scope, scope.descendant_count):
                _check(n.type not in {"global_statement", "with_statement", "for_in_statement"}, _SHAPE)
                if n.type == "identifier":
                    _check(n.end_byte - n.start_byte <= 128 and n.text.isascii()
                           and b"\\" not in n.text and n.text not in {b"eval", b"exec", b"globals"}, _SHAPE)
                if n.type in {"update_expression", "assignment_expression", "augmented_assignment_expression"}:
                    left = n.child_by_field_name("left") or n.child_by_field_name("argument")
                    _check(_name(left) not in names, _SHAPE)
        query.return_scopes[scope] = names
    _check(query.return_scopes[scope][key] == 1, _SHAPE)


def _actual(query, unit, node):
    if node.type != "identifier":
        _check(query.literal(node, unit.lang) == "integer", _ACTUAL)
        return
    _binding(_name(node), unit.lang)
    decl = unit.bindings.declaration(node)
    _check(decl and decl.start_byte < node.start_byte, _ACTUAL)
    local = unit.data_slice
    if any("limit" in reason for reason in local.reasons):
        raise _Limit("local source analysis limit exceeded")
    uses = local.index.get(node, ())
    _check(not local.reasons and len(uses) == 1, _ACTUAL)
    use = unit.reaching.uses[uses[0]]
    _check(use["definitions"] and not use["mayBeUnassigned"], _ACTUAL)


def project(query, file, unit, call, target):
    """Only this frame's actual is returned, even for a repeated selector."""
    try:
        lang = unit.lang
        fn = call.child_by_field_name("function") or call.child_by_field_name("name")
        key = _name(fn)
        _check(file == target.file and 1 <= len(target.arguments) <= 8
               and children(call) == [fn, call.child_by_field_name("arguments")]
               and not unit.bindings.issues and not unit.bindings.declaration(fn), _SHAPE)
        query.spend(call.descendant_count)
        callee = query.callers.unit_for(target.unit, lang)
        accepted, _ = query.enter(file, callee)
        _check(accepted and query.signatures[target.unit] == target.params, _SHAPE)
        _scope(query, file, unit, target, key)
        if target.unit not in query.selectors:
            index = _selection(target, lang)
            # _selection checked all wrapper kinds, including Go's expression
            # list and Rust's optional explicit return.
            read = target.unit.child_by_field_name("body")
            while read.type != "identifier":
                read = _one(read)
            formal = target.params[index]
            _check(not callee.bindings.issues and callee.bindings.declaration(read) == formal
                   and callee.bindings.unchanged_parameter(read), _SHAPE)
            query.selectors[target.unit] = index, read, formal
        index, read, formal = query.selectors[target.unit]
        for actual in target.arguments:
            _actual(query, unit, actual)
    except _Unknown as exc:
        raise Unresolved(str(exc)) from None
    actual = target.arguments[index]
    return actual, dict(kind="return-argument", call=_at(file, call), target=_at(file, target.unit),
                        returned=_at(file, read), formal=_at(file, formal),
                        argument=_at(file, actual), index=index)
