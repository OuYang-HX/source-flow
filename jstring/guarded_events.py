"""Feasible statement-protocol visits under immutable Boolean parameters.

Each bit denotes a complete valuation in declaration order. A block can be
revisited with a different history or state but never with a changed value
of a parameter. A finite visit does not imply eventual termination.
"""
from __future__ import annotations

from collections import OrderedDict

from tree_sitter import Node

from .decision_errors import is_strict
from .arguments import _at
from .direct_calls import Unresolved, parameters
from .event_order import _Unknown
from .event_protocol import ProtocolContract, _anchors, _validate
from .model import children
from .name_checks import _TS, _ECMA, _check, _name
from .predicates import parts
from .py_bindings import _Scope, _Unknown as _ScopeUnknown


_TYPES = {"java": b"boolean", "python": b"bool", "go": b"bool", "c": b"_Bool", "cpp": b"bool", "rust": b"bool",
          **dict.fromkeys(_TS, b"boolean")}
_SIMPLE = "expected a pure atomic statement"
_TEST = "expected a condition over immutable Boolean parameters"
_SHAPE = "expected a plain Boolean signature"


def _formals(flow, file, unit, *, boolean_inputs=False):
    fn, lang = unit.node, unit.lang
    slots = parameters(fn, lang)
    _check(len(slots) <= 6, "Boolean input limit exceeded")
    _check(not unit.bindings.issues, "uncertain local bindings")
    _check(type(boolean_inputs) is bool and (not boolean_inputs or lang == "javascript"), _SHAPE)
    if lang == "python":
        root = flow.ev.root_of(file)
        _check(fn.parent == root, "expected a top-level function")
        module = _Scope(root, 8192)
        _check(not module.effects and not module.external and "bool" not in module.locals,
               "uncertain Python Boolean binding")
    elif lang == "go":
        root = flow.ev.root_of(file)
        _check(not any(c.type == "import_declaration" for c in children(root)), "uncertain Go imports")
        for name in ("bool", "true", "false"):
            flow.resolver.types._go_builtin(file, name)
    elif lang == "c":
        # Before C23, true and false may be ordinary identifiers. The
        # grammar can still classify their reads as Boolean tokens.
        for name in ("true", "false"):
            _check(flow.ev._c_bool_context(file, name), "uncertain C Boolean spelling")
    elif lang == "javascript":
        _check(not slots or boolean_inputs, "untyped parameters outside the Boolean model")
        if boolean_inputs:
            params = fn.child_by_field_name("parameters")
            _check(fn.type == "function_declaration" and params and slots
                   and children(params) == list(slots)
                   and len({p.text for p in slots}) == len(slots), _SHAPE)
    elif lang == "rust" and (slots or fn.child_by_field_name("return_type")):
        root = flow.ev.root_of(file)
        _check(fn.parent == root and all(c.type == "function_item" for c in children(root))
               and flow.primitive_context(file, lang), "uncertain Rust Boolean spelling")
    _check(not slots or lang in _TYPES or boolean_inputs, _SHAPE)
    reserved = {b"bool", b"true", b"false", b"_"} if lang == "go" else set()
    for p in slots:
        _check(_name(p) not in reserved, _SHAPE)
        if boolean_inputs:
            _check(p.text not in {b"eval", b"arguments"} and unit.bindings.declaration(p) == p, _SHAPE)
            continue
        parent = p.parent
        annotation = parent.child_by_field_name("type")
        if lang in _TS:
            _check(parent.type == "required_parameter" and annotation
                   and annotation.type == "type_annotation" and len(children(annotation)) == 1, _SHAPE)
            annotation = children(annotation)[0]
        elif lang == "python":
            _check(parent.type == "typed_parameter", _SHAPE)
        elif lang in {"c", "cpp"}:
            _check(parent.type == "parameter_declaration" and children(parent) == [annotation, p], _SHAPE)
        elif lang == "java":
            _check(not parent.child_by_field_name("dimensions"), _SHAPE)
        elif lang == "rust":
            _check(parent.type == "parameter" and children(parent) == [p, annotation] and
                   annotation.type == "primitive_type", _SHAPE)
        _check(annotation and annotation.text == _TYPES[lang]
               and unit.bindings.declaration(p) == p, _SHAPE)
    names = {p.text for p in slots}
    _check(all(not writes for key, _, _, writes in unit.bindings.references() if key in slots),
           "written Boolean parameter")
    for key, _, _, _ in unit.bindings.locals_in_order():
        if key not in slots:
            name = _name(key)
            _check(name not in names and name not in reserved,
                   "shadowed parameter or Boolean binding")
    return slots


def _condition(expr, unit, masks, full, depth=0):
    _check(depth <= 24 and expr.child_count <= 16, "Boolean expression limit exceeded")
    kind = expr.type
    if kind == "identifier":
        _name(expr)
        slot = unit.bindings.declaration(expr)
        _check(slot in masks, _TEST)
        return masks[slot]
    if kind in {"true", "false"}:
        return full if kind == "true" else 0
    if kind == "boolean_literal" and unit.lang == "rust" and expr.text in {b"true", b"false"}:
        return full if expr.text == b"true" else 0
    if unit.lang == "c" and kind == "number_literal" and expr.text in {b"1", b"0"}:
        return full if expr.text == b"1" else 0
    tokens = parts(expr)

    def sub(i):
        return _condition(tokens[i], unit, masks, full, depth + 1)

    if kind in {"parenthesized_expression", "condition_clause"}:
        _check(len(tokens) == 3 and tokens[0].type == "(" and tokens[2].type == ")", _TEST)
        return sub(1)
    if kind in {"unary_expression", "not_operator"}:
        _check(len(tokens) == 2 and tokens[0].type in {"!", "not"}, _TEST)
        return full ^ sub(1)
    _check(kind in {"binary_expression", "comparison_operator", "boolean_operator"} and len(tokens) == 3, _TEST)
    # Both operands must be pure Boolean expressions, even in skipped arms.
    left, right = sub(0), sub(2)
    op = tokens[1].type
    if op in {"and", "&&"}:
        return left & right
    if op in {"or", "||"}:
        return left | right
    if op in {"!=", "!=="}:
        return left ^ right
    _check(op in {"==", "==="}, _TEST)
    return full ^ left ^ right


def _literal(node):
    return node and (node.type in {"true", "false"} or
                     node.type in {"integer", "number", "number_literal", "decimal_integer_literal", "int_literal"}
                     and node.end_byte - node.start_byte <= 6 and node.text.isdigit())


def _atomic(unit, site, names, function):
    """Reject every effect except a fresh literal local or a standalone marker."""
    kind = site.type
    items = children(site)
    if unit.lang == "go" and kind == "return_statement" and len(items) == 1 and items[0].type == "expression_list":
        items = children(items[0])
        _check(len(items) == 1, _SIMPLE)
    if unit.lang == "rust" and kind == "return_expression":
        # rust_events.validate has already checked the literal and declared type.
        return False
    if kind in {"pass_statement", "break_statement", "continue_statement", "return_statement"}:
        _check(not items or kind == "return_statement" and len(items) == 1 and _literal(items[0]), _SIMPLE)
        return False
    if kind in {"local_variable_declaration", "lexical_declaration", "declaration"}:
        if unit.lang in _ECMA:
            _check(len(items) == 1, _SIMPLE)
        else:
            _check(len(items) == 2 and items[0].text in {b"int", b"boolean", b"bool", b"_Bool"}, _SIMPLE)
        binding = items[-1]
        _check(binding.type in {"variable_declarator", "init_declarator"} and len(children(binding)) == 2, _SIMPLE)
        target = binding.child_by_field_name("name") or binding.child_by_field_name("declarator")
        _check(_name(target) not in names and _literal(binding.child_by_field_name("value")), _SIMPLE)
        return False
    _check(kind == "expression_statement" and len(items) == 1, _SIMPLE)
    expr = items[0]
    if unit.lang == "python" and expr.type == "assignment":
        _check(len(children(expr)) == 2 and _name(expr.child_by_field_name("left")) not in names
               and _literal(expr.child_by_field_name("right")), _SIMPLE)
        return False
    _check(expr.type in {"call", "call_expression", "method_invocation"}, _SIMPLE)
    fn = expr.child_by_field_name("name") or expr.child_by_field_name("function")
    args = expr.child_by_field_name("arguments")
    _check(_name(fn) not in names | {function} and unit.bindings.declaration(fn) is None
           and args and not children(args) and children(expr) == [fn, args], _SIMPLE)
    return True


def _compile(flow, file, unit, graph, boolean_inputs=False, *, boolean_locals=False, markers=None,
             positional_calls=False):
    """Precompute disjoint edge masks once for all contracts on this function."""
    slots = _formals(flow, file, unit, boolean_inputs=boolean_inputs)
    count = 1 << len(slots)
    full = (1 << count) - 1
    masks = {slot: sum(1 << i for i in range(count) if (i >> bit) & 1)
             for bit, slot in enumerate(reversed(slots))}
    names = {p.text for p in slots}
    fn = unit.node
    if unit.lang in {"c", "cpp"}:
        decl = fn.child_by_field_name("declarator")
        _check(decl and decl.type == "function_declarator", _SHAPE)
        function = _name(decl.child_by_field_name("declarator"))
    else:
        function = _name(fn.child_by_field_name("name"))
    edges = [[] for _ in graph["blocks"]]
    for edge in graph["edges"]:
        edges[edge["from"]].append((edge["to"], edge["kind"]))
    if boolean_locals:
        from .local_flags import compile_rows
        calls = compile_rows(unit, graph, edges, masks, full, function, markers=markers,
                             positional_calls=positional_calls)
    else:
        calls = _fixed_rows(unit, graph, edges, masks, full, names, function)
    assumptions = ["valid ordinary function", "all parameters are immutable primitive Boolean values",
                   "normal completion of atomic evaluations", "finite visits only"]
    if boolean_locals:
        assumptions.append("acyclic control with initialized primitive Boolean locals")
    if calls and markers is None:
        assumptions.append("standalone calls terminate normally without side effects")
    if unit.lang in _TS | {"python"}:
        assumptions.append("all actual arguments satisfy the supplied Boolean annotations")
    if boolean_inputs:
        assumptions.append("caller supplies a primitive Boolean for every JavaScript parameter")
    if unit.lang in {"c", "cpp"}:
        assumptions.append("no external preprocessing or nonlocal transfers")
    return slots, edges, assumptions


def _fixed_rows(unit, graph, edges, masks, full, names, function):
    calls = False
    for owner, block, outgoing in zip(unit.cfg.block_nodes(), graph["blocks"], edges, strict=True):
        kind = block["kind"]
        if kind in {"branch", "loop"}:
            if kind == "loop" and owner.type == "for" and len(outgoing) == 1 and outgoing[0][1] == "next":
                outgoing[0] = outgoing[0][0], full
                continue
            _check(len(outgoing) == 2 and {label for _, label in outgoing} == {"true", "false"}, _TEST)
            yes = _condition(owner, unit, masks, full)
            outgoing[:] = [(dst, yes if label == "true" else full ^ yes) for dst, label in outgoing]
        elif kind == "exit":
            _check(not outgoing, "unconfirmed function exit")
        else:
            _check(kind in {"entry", "statement", "break", "continue", "return"} and len(outgoing) == 1,
                   "unsupported statement graph")
            if kind != "entry":
                calls |= _atomic(unit, owner, names, function)
            outgoing[0] = outgoing[0][0], full
    return calls


class _Cache:
    def __init__(self, *, boolean_locals=False):
        self.boolean_locals = boolean_locals
        self.results = OrderedDict()
        self.weight = 0

    def get(self, flow, file, unit, graph, boolean_inputs):
        key = (file, unit.node, boolean_inputs)
        if key not in self.results:
            try:
                program = _compile(flow, file, unit, graph, boolean_inputs, boolean_locals=self.boolean_locals)
                issue = None
            except (_Unknown, Unresolved, _ScopeUnknown) as exc:
                program, issue = None, str(exc)
            weight = len(graph["blocks"]) if program else 1
            self.results[key] = program, issue, weight
            self.weight += weight
            while self.weight > 4096 or len(self.results) > 64:
                self.weight -= self.results.popitem(last=False)[1][2]
        self.results.move_to_end(key)
        program, issue, _ = self.results[key]
        if issue is not None:
            raise _Unknown(issue)
        return program


def _routes(edges, arity, target, table, initial, *, true_mask=None):
    """Breadth first over disjoint input masks at each product vertex.

    New bits travel along one concrete predecessor chain. Masks are never
    unioned across parents in the queue. This preserves the reconstructible
    path for every newly observed visit, also after traversing a back edge.
    """
    full = (1 << (1 << arity)) - 1
    entry = (0, initial, False)
    queue, known = [(entry, full, -1)], {entry: full}
    reached, support, first = 0, {}, {}
    for i, ((block, state, seen), inputs, _) in enumerate(queue):
        following = table[block][state] if block in table else state
        if block == target:
            reached |= inputs
            if true_mask is None:
                visit = state, following, seen
                support[visit] = support.get(visit, 0) | inputs
                first.setdefault(visit, i)
            else:
                # Split at the decision even if both arms share a successor.
                for outcome, part in ((False, inputs & ~true_mask), (True, inputs & true_mask)):
                    if part:
                        visit = state, following, seen, outcome
                        support[visit] = support.get(visit, 0) | part
                        first.setdefault(visit, i)
        for dst, eligible in edges[block]:
            next_step = dst, following, seen or block == target
            previous = known.get(next_step, 0)
            delta = inputs & eligible & ~previous
            if delta:
                _check(len(queue) < 16384, "guarded event exploration limit exceeded")
                known[next_step] = previous | delta
                queue.append((next_step, delta, i))
    witnesses, remaining = [], 8192
    for visit, index in first.items():
        mask = queue[index][1] & support[visit]
        choice = (mask & -mask).bit_length() - 1
        route = []
        while index >= 0:
            _check(remaining, "guarded event witness limit exceeded")
            remaining -= 1
            route.append(queue[index][0][0])
            index = queue[index][2]
        witnesses.append(dict(before=visit[0], after=visit[1], repeated=visit[2],
                              supportCount=support[visit].bit_count(),
                              inputs=[bool(choice & (1 << bit)) for bit in reversed(range(arity))],
                              blocks=route[::-1]))
        if true_mask is not None:
            witnesses[-1]["condition"] = visit[3]
    return witnesses, reached.bit_count()


def _program(flow, file, unit, graph, boolean_inputs, boolean_locals, key):
    if boolean_locals:
        key = "_local_flags_cache"
    cache = getattr(flow, key, None)
    if cache is None:
        cache = _Cache(boolean_locals=boolean_locals)
        setattr(flow, key, cache)
    return cache.get(flow, file, unit, graph, boolean_inputs)


def describe(flow, file: str, node: Node, unit, *, contract: ProtocolContract | None = None,
             boolean_inputs: bool = False, boolean_locals: bool = False) -> dict:
    """Observe a typed event protocol at a statement or the ordinary exit."""
    try:
        _check(type(boolean_inputs) is bool and type(boolean_locals) is bool, _SHAPE)
        _validate(flow, file, node, unit, contract, literal_returns=True,
                  defer_rust_conditions=boolean_locals, defer_rust_locals=boolean_locals)
        graph, target, sites = _anchors(file, node, unit, contract)
        slots, edges, assumptions = _program(flow, file, unit, graph, boolean_inputs, boolean_locals,
                                            "_guarded_event_cache")
        table = {site["block"]: row for site, row in zip(sites, contract.transitions, strict=True)}
        witnesses, reached = _routes(edges, len(slots), target["block"], table, contract.initial)
    except (_Unknown, ValueError, RecursionError, OverflowError) as exc:
        if is_strict() and not isinstance(exc, _Unknown):
            raise
        reason = str(exc) if isinstance(exc, _Unknown) else "incomplete or excessive guarded event model"
        return dict(kind="guarded-events", complete=False, status="unknown", phase="unknown",
                    assumptions=[], reasons=[reason], before=[], after=[], states=[], target=None,
                    parameters=[], inputCount=None, reachedInputs=None, events=[], witnesses=[])
    before = sorted({w["before"] for w in witnesses})
    after = sorted({w["after"] for w in witnesses})
    states = after if contract.phase == "after" else before
    accepted = sum(state in contract.allowed for state in states)
    status = ("unreachable" if not states else "all" if accepted == len(states)
              else "none" if not accepted else "mixed")
    return dict(kind="guarded-events", complete=True, status=status, phase=contract.phase,
                assumptions=list(assumptions), reasons=[], before=before, after=after,
                states=list(states), target=target, parameters=[_at(file, p) for p in slots],
                inputCount=1 << len(slots), reachedInputs=reached, events=sites, witnesses=witnesses)
