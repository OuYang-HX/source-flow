"""A small protocol per explicitly named logical ticket in a statement CFG.

A ticket is identified by one declared integer origin in the supplied source.
Copying a variable copies its current ticket. Rebinding the original does not
redirect a prior copy. No heap identity or implicit event is inferred.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import re

from tree_sitter import Node

from .decision_errors import is_strict
from .arguments import _at
from .direct_calls import Unresolved
from .event_order import _Unknown
from .event_protocol import ProtocolContract, _anchors, _validate
from .guarded_events import _ECMA, _TS, _check, _condition, _formals, _name, _routes
from .model import children
from .predicates import parts
from .py_bindings import _Unknown as _ScopeUnknown
from .structure import enclosing, function_name


@dataclass(frozen=True, slots=True, repr=False)
class AliasContract:
    """Ticket and event indexes use contract order. All positions share one tree."""

    file: str
    node: Node
    tickets: tuple[Node, ...]
    events: tuple[Node, ...]
    transitions: tuple[tuple[int, ...], ...]
    initial: int
    allowed: tuple[int, ...]
    phase: str
    boolean_inputs: bool = False
    returns: str | None = None
    declarations: str | None = None


_BINDING = "expected a direct scalar declaration or local copy"
_ARGUMENT = "expected a standalone marker with one local argument"
_UNBOUND = "ticket read without a binding"
_INTEGERS = {"decimal_integer_literal", "int_literal", "integer_literal", "integer", "number", "number_literal"}


def _contract(flow, file, node, unit, spec):
    _check(type(spec) is AliasContract, "explicit ticket event contract required")
    _check(spec.returns is None or type(spec.returns) is str and spec.returns in ("parameters", "forwarded"),
           "expected parameter returns")
    _check(spec.declarations is None or (type(spec.declarations) is str and spec.declarations == "go-int"
                                        and unit.lang == "go"), "expected Go integer declarations")
    p = ProtocolContract(spec.file, spec.node, spec.events, spec.transitions, spec.initial, spec.allowed, spec.phase)
    _validate(flow, file, node, unit, p, ticket_returns=spec.returns is not None)
    tickets = spec.tickets
    _check(type(tickets) is tuple and 1 <= len(tickets) <= 4, "expected one to four ticket origins")
    for n in tickets:
        _check(isinstance(n, Node) and n.type in _INTEGERS and n.end_byte-n.start_byte <= 5
               and re.fullmatch(rb"0|[1-9][0-9]*", n.text) and int(n.text) <= 32767
               and enclosing(n) == unit.node and flow.ev.exact_node(file, *n.byte_range) == n,
               "expected an exact small decimal ticket origin in this function")
    _check(len({n.text for n in tickets}) == len(tickets), "distinct ticket values required")
    return _anchors(file, node, unit, p)


def _one(node):
    items = children(node)
    _check(len(items) == 1, _BINDING)
    return items[0]


def _plain(value):
    """Permit grouping and the single expression-list wrapper used by Go."""
    for _ in range(12):
        _check(value is not None, _BINDING)
        if value.type not in {"expression_list", "parenthesized_expression"}:
            return value
        value = _one(value)
    raise _Unknown("ticket operand nesting limit exceeded")


def _go_initializer(owner, name):
    """Accept one initialized scalar, including a single spec in a group."""
    spec = _one(owner)
    if spec.type == "var_spec_list":
        spec = _one(spec)
    _check(spec.type == "var_spec" and spec.children_by_field_name("name") == [name], _BINDING)
    hint = spec.child_by_field_name("type")
    if hint is not None:
        _check(hint.type == "type_identifier" and hint.end_byte - hint.start_byte == 3 and hint.text == b"int",
               "expected a built-in Go int")
    value = spec.child_by_field_name("value")
    _check(value and value.type == "expression_list" and
           children(spec) == ([name, hint, value] if hint else [name, value]), _BINDING)
    return _one(value)


def _copy(owner, lang, ins, declarations=None):
    """Only identity-preserving storage and an entire direct RHS are accepted."""
    action = ins.action
    name = action.target
    _check(action.kind == "bind" and not action.compound and not ins.conditional and name is not None,
           _BINDING)
    declared = name == ins.slot
    expr = _one(owner) if owner.type == "expression_statement" else owner
    if expr.type in {"assignment", "assignment_expression", "assignment_statement", "short_var_declaration"}:
        tokens = parts(expr)
        short = expr.type == "short_var_declaration"
        _check(len(tokens) == 3 and tokens[1].type == (":=" if short else "=")
               and _plain(tokens[0]) == name and (lang == "python" or short == declared), _BINDING)
        if lang in _ECMA:
            _check(ins.slot.parent.parent.type == "lexical_declaration"
                   and parts(ins.slot.parent.parent)[0].type == "let", "immutable or indirect local")
        if lang == "rust":
            _check(any(n.type == "mutable_specifier" for n in children(ins.slot.parent)), "immutable Rust local")
        rhs = tokens[2]
    elif declarations == "go-int" and expr.type == "var_declaration":
        _check(lang == "go" and declared, _BINDING)
        rhs = _go_initializer(expr, name)
    elif expr.type in {"local_variable_declaration", "declaration"}:
        fields = children(expr)
        _check(declared and len(fields) == 2 and fields[0].text == b"int" and fields[1] == name.parent
               and name.parent.type in {"variable_declarator", "init_declarator"}
               and len(children(name.parent)) == 2, _BINDING)
        rhs = name.parent.child_by_field_name("value")
    elif expr.type == "lexical_declaration":
        _check(declared and _one(expr) == name.parent and parts(expr)[0].type in {"let", "const"}, _BINDING)
        annotation = name.parent.child_by_field_name("type")
        if annotation:
            _check(_one(annotation).text == b"number", _BINDING)
        rhs = name.parent.child_by_field_name("value")
    elif expr.type == "let_declaration":
        hint = expr.child_by_field_name("type")
        _check(declared and (not hint or hint.text == b"i32"), _BINDING)
        rhs = expr.child_by_field_name("value")
    else:
        raise _Unknown(_BINDING)
    rhs = _plain(rhs)
    _check(rhs == _plain(action.value), _BINDING)
    return rhs


def _local(node, unit, slots):
    _name(node)
    decl = unit.ir.bindings.declaration(node)
    _check(decl in slots and (unit.lang == "python" or decl.start_byte <= node.start_byte), _UNBOUND)
    return slots[decl]


def _marker(unit, owner, ins, slots, names):
    expr = _one(owner) if owner.type == "expression_statement" else owner
    _check(ins.action.kind == "expr" and ins.action.value == expr
           and expr.type in {"call", "method_invocation", "call_expression"}, _ARGUMENT)
    fn = expr.child_by_field_name("function") or expr.child_by_field_name("name")
    args = expr.child_by_field_name("arguments")
    _check(_name(fn) not in names and args and children(expr) == [fn, args] and len(children(args)) == 1,
           _ARGUMENT)
    read = children(args)[0]
    return read, _local(read, unit, slots)


def _replace(values, index, item):
    return values[:index] + (item,) + values[index+1:]


@dataclass(slots=True)
class _Transfer:
    """A lazy row in the shared guarded search over one correlated product state."""

    work: list[int]
    source: int | None = None
    constant: int | None = None
    write: int | None = None
    event: int | None = None
    transition: tuple[int, ...] = ()
    arguments: tuple[int, ...] = ()

    def __getitem__(self, state):
        self.work[0] -= 1
        _check(self.work[0] >= 0, "ticket exploration limit exceeded")
        if self.source is None and self.constant is None:
            return state
        env, vector, recent = state
        if self.arguments:
            _check(all(env[i] is not None for i in self.arguments), _UNBOUND)
        ticket = env[self.source] if self.source is not None else self.constant
        _check(ticket is not None, _UNBOUND)
        if self.write is not None:
            return _replace(env, self.write, ticket), vector, recent
        after = _replace(vector, ticket, self.transition[vector[ticket]])
        return env, after, _replace(recent, self.event, ticket)


def _compile(flow, file, unit, graph, sites, contract):
    ir = unit.ir
    _check(not ir.reasons and ir.graph is unit.cfg and ir.edges == graph["edges"],
           "incomplete or inconsistent ticket instructions")
    if unit.lang == "rust":
        # A type alias can shadow a primitive spelling even without formals.
        root = flow.ev.root_of(file)
        _check(all(c.type == "function_item" for c in children(root))
               and flow.primitive_context(file, unit.lang), "uncertain Rust primitive binding")
    flags = _formals(flow, file, unit, boolean_inputs=contract.boolean_inputs)
    _check(tuple(ir.params) == flags and len(ir.slots) <= 32, "unsupported or excessive ticket bindings")
    slots = {d: i for i, d in enumerate(d for d in ir.slots if d not in flags)}
    locals_ = [dict(**_at(file, d), writes=[]) for d in slots]
    names = {_name(d) for d in ir.slots}
    fn = function_name(unit.node, unit.lang)
    _check(fn and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", fn), "expected a simple function name")
    names.add(fn.encode())
    if contract.declarations == "go-int":
        flow.resolver.types._go_builtin(file, "int")
        _check(not names.intersection({b"int", b"bool", b"true", b"false", b"_"}),
               "uncertain Go local binding")
    count = 1 << len(flags)
    full = (1 << count) - 1
    masks = {slot: sum(1 << i for i in range(count) if i & (1 << bit))
             for bit, slot in enumerate(reversed(flags))}
    sources = {n: i for i, n in enumerate(contract.tickets)}
    tickets = [_at(file, n) for n in contract.tickets]
    markers = {site["block"]: i for i, site in enumerate(sites)}
    edges, table, work = [], {}, [8192]
    projections = None
    if contract.returns:
        from .ticket_returns import Forwarding, Projections
        factory = Forwarding if contract.returns == "forwarded" else Projections
        projections = factory(flow, file, unit, names)
    for index, block in enumerate(ir.blocks):
        kind, owner = block["kind"], ir.nodes[index]
        out, code = ir.succ[index], ir.code[index]
        step = table[index] = _Transfer(work)
        if kind in {"branch", "loop"}:
            _check(len(out) == 2 and {tag for _, tag in out} == {"true", "false"}
                   and len(code) == 1 and code[0].action.kind == "test", "unsupported ticket branch")
            yes = _condition(owner, unit, masks, full)
            edges.append([(dst, yes if tag == "true" else full ^ yes) for dst, tag in out])
            continue
        _check(kind in {"entry", "exit", "return", "break", "continue", "statement"}
               and len(out) == int(kind != "exit"), "unsupported ticket control flow")
        edges.append([(dst, full) for dst, _ in out])
        if kind != "statement":
            if kind in {"return", "break", "continue"}:
                _check(not children(owner), "only bare transfers supported")
            _check(index not in markers, _ARGUMENT)
            continue
        _check(len(code) == 1, "expected one scalar copy or marker per statement")
        ins = code[0]
        if index in markers:
            event = markers[index]
            argument, slot = _marker(unit, owner, ins, slots, names)
            step.source, step.event, step.transition = slot, event, contract.transitions[event]
            sites[event].update(argument=_at(file, argument), slot=slot)
            continue
        _check(ins.slot in slots, _BINDING)
        rhs = _copy(owner, unit.lang, ins, contract.declarations)
        step.write = slots[ins.slot]
        site = dict(block=index, **_at(file, ins.action.target))
        if rhs in sources:
            ticket = step.constant = sources.pop(rhs)
            tickets[ticket].update(block=index)
            site.update(ticket=ticket)
        else:
            if projections and rhs.type in {"call", "call_expression", "method_invocation"}:
                args, selected, link = projections.resolve(rhs)
                step.arguments = tuple(_local(arg, unit, slots) for arg in args)
                _check(ins.slot != ins.action.target or step.write not in step.arguments,
                       "self-initializing ticket")
                rhs = args[selected]
                site.update(returnLink=link)
            step.source = _local(rhs, unit, slots)
            _check(ins.slot != ins.action.target or step.source != step.write, "self-initializing ticket")
            site.update(sourceSlot=step.source, read=_at(file, rhs))
        locals_[step.write]["writes"].append(site)
    _check(not sources and all("slot" in site for site in sites), "unbound ticket or event position")
    for local in locals_:
        local["writes"].sort(key=lambda row: row["byteOffset"]["start"])
    return flags, edges, table, tickets, locals_


def _pairs(histories, count):
    result = []
    for left, right in combinations(range(count), 2):
        flags = set()
        missing = False
        for values in histories:
            a, b = values[left], values[right]
            if a is None or b is None:
                missing = True
            else:
                flags.add(a == b)
        relation = ("absent" if not flags else "mixed" if len(flags) > 1
                    else "same" if True in flags else "distinct")
        result.append(dict(left=left, right=right, relation=relation, missing=missing))
    return result


def _unknown(reason):
    return dict(kind="alias-events", complete=False, status="unknown", phase="unknown", reasons=[reason],
                assumptions=[], events=[], tickets=[], slots=[], target=None, parameters=[], pairs=[],
                inputCount=None, reachedInputs=None, before=[], after=[], states=[], witnesses=[])


def describe(flow, file, node, unit, *, contract: AliasContract | None = None):
    """Classify finite visits. The allowed set must contain every ticket's state."""
    try:
        graph, target, events = _contract(flow, file, node, unit, contract)
        flags, edges, table, tickets, slots = _compile(flow, file, unit, graph, events, contract)
        initial = (None,) * len(slots), (contract.initial,) * len(tickets), (None,) * len(events)
        visits, reached = _routes(edges, len(flags), target["block"], table, initial)
        _check(len(visits) <= 128, "ticket observation limit exceeded")
    except (_Unknown, Unresolved, _ScopeUnknown) as exc:
        return _unknown(str(exc))
    except (ValueError, OverflowError, RecursionError):
        if is_strict():
            raise
        return _unknown("incomplete or excessive ticket model")

    before, after = [sorted({w[side][1] for w in visits}) for side in ("before", "after")]
    phase = "after" if contract.phase == "after" else "before"
    states = after if phase == "after" else before
    passes = [all(s in contract.allowed for s in vector) for vector in states]
    status = ("unreachable" if not passes else "all" if all(passes) else "none" if not any(passes) else "mixed")
    pairs = _pairs([w[phase][2] for w in visits], len(events))
    for w in visits:
        for key in ("before", "after"):
            env, vector, recent = w[key]
            w[key] = list(vector)
            w["bindings" + key.title()] = list(env)
            w["last" + key.title()] = list(recent)
    assumptions = ["valid ordinary function with immutable Boolean inputs",
                   "distinct declared ticket origins, reused across visits",
                   "declared standalone markers terminate normally without side effects",
                   "finite visits only"]
    if contract.returns and any("returnLink" in w for local in slots for w in local["writes"]):
        assumptions.append("direct same-file parameter returns with stable scalar bindings")
        if contract.returns == "forwarded":
            assumptions.append("forwarding helpers have stable bindings and no implicit effects")
    if unit.lang in _TS | {"python"}:
        assumptions.append("actual arguments satisfy the Boolean annotations")
    if contract.boolean_inputs:
        assumptions.append("caller supplies a primitive Boolean for every JavaScript parameter")
    if unit.lang in {"c", "cpp"}:
        assumptions.append("no external preprocessing or nonlocal transfers")
    return dict(kind="alias-events", complete=True, status=status, phase=contract.phase,
                reasons=[], assumptions=assumptions, events=events, tickets=tickets, slots=slots, target=target,
                parameters=[_at(file, p) for p in flags], inputCount=1 << len(flags), reachedInputs=reached,
                pairs=pairs, before=list(map(list, before)), after=list(map(list, after)),
                states=list(map(list, states)), witnesses=visits)
