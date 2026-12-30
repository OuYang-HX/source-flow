"""Opt-in same-file selector edges. Never enumerate callers of a selector."""
from collections import Counter, OrderedDict
from typing import NamedTuple

from .argument_sources import ArgumentSources, _LANGUAGES, _Limit, _Query, _result
from .direct_calls import Unresolved
from .event_order import _Unknown
from .guarded_events import _ECMA, _check, _name
from .model import children
from .structure import FUNCTIONS, _walk
from .ticket_returns import _binding, _one, _selection

_SHAPE = "expected a unique direct scalar parameter return"
_ACTUAL = "expected assigned local reads or small integer arguments"


class _Point(NamedTuple):
    """Immutable file position, expanded once per occurrence on delivery."""

    file: str
    line: int
    start: int
    end: int


def _point(file, node):
    return _Point(file, node.start_point.row + 1, node.start_byte, node.end_byte)


def _render(value):
    if type(value) is _Point:
        return {"file": value.file, "line": value.line,
                "byteOffset": {"start": value.start, "end": value.end}}
    if type(value) is dict:
        return {key: _render(item) for key, item in value.items()}
    if type(value) is list:
        return [_render(item) for item in value]
    return value


class _Reports:
    """Only complete projected answers in a single immutable callers index."""

    def __init__(self):
        self.entries = OrderedDict()
        self.weight = 0

    def get(self, key):
        cached = self.entries.get(key)
        if cached is None:
            return None
        answer, checks, weight = cached
        # Reconfirm every distinct selector. In particular an unexpected
        # error in the strict return check must remain visible to the caller.
        try:
            valid = all(_selection(target, lang) == index for target, lang, index in checks)
        except _Unknown:
            valid = False
        if valid:
            self.entries.move_to_end(key)
            return answer
        del self.entries[key]
        self.weight -= weight
        return None

    def put(self, key, report, query):
        checks = tuple(query.return_checks)
        weight = 1 + query.sites + len(query.paths) + len(checks)
        self.entries[key] = report, checks, weight
        self.weight += weight
        while len(self.entries) > 16 or self.weight > 512:
            self.weight -= self.entries.popitem(last=False)[1][2]


def describe(callers, file, node, unit):
    return _render(_snapshot(callers, file, node, unit))


def _snapshot(callers, file, node, unit):
    """Private report with packed locations. Only describe publishes it."""
    if (len(file) > 1024 or unit.lang not in _LANGUAGES or node.type != "identifier"
            or node.has_error or unit.node.type not in FUNCTIONS):
        return _result([], ["expected a formal or local read in this snapshot"])
    # The contract has one fixed set of budgets, independent of the
    # direct-literal policy and all ordinary argument-source caches.
    key = file, node, unit.node
    reports = callers._projected_reports
    if reports is not None:
        cached = reports.get(key)
        if cached is not None:
            return cached
    query = _Query(ArgumentSources(callers), returns=True, at=_point)
    report = query.run(file, node, unit)
    report["limitations"][-1] = "no heap or control dependence; same-file scalar parameter returns only"
    if report["complete"] and query.return_checks:
        if reports is None:
            reports = callers._projected_reports = _Reports()
        reports.put(key, report, query)
    return report


def _scope(query, file, unit, target, key, *, field_targets=frozenset()):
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
        # Charge the full traversal on every new query even when a prior
        # complete namespace check can be reused inside this snapshot.
        shared = query.callers._projected_scopes
        # A Node wrapper can retain the child wrappers populated by _walk.
        # The callers index owns one immutable tree per file throughout.
        scope_key = file, scope.id
        if shared is not None and (cached := shared.get(scope_key)) is not None:
            query.return_scopes[scope] = cached
            _check(cached[key] == 1, _SHAPE)
            return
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
                    # The local text solver accounts for simple own-field
                    # stores on each active input row. Such a target cannot
                    # replace a module binding. Other clients pass no targets.
                    if (field_targets and left in field_targets and
                            left.type in {"member_expression", "subscript_expression"}):
                        continue
                    _check(_name(left) not in names, _SHAPE)
        query.return_scopes[scope] = names
        if len(names) <= 128:
            if shared is None:
                shared = query.callers._projected_scopes = {}
            if len(shared) < 4:
                shared[scope_key] = names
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
            query.return_checks.append((target, lang, index))
        index, read, formal = query.selectors[target.unit]
        for actual in target.arguments:
            _actual(query, unit, actual)
    except _Unknown as exc:
        raise Unresolved(str(exc)) from None
    actual = target.arguments[index]
    return actual, dict(kind="return-argument", call=query.at(file, call), target=query.at(file, target.unit),
                        returned=query.at(file, read), formal=query.at(file, formal),
                        argument=query.at(file, actual), index=index)
