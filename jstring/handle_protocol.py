"""Demand-driven effects on explicit, opaque handles in a straight-line prefix.

Summaries map ordered events and one optional return to formal indices. Each
call substitutes actuals, which need not be distinct. Only the caller can
acquire fresh identities or lose its final binding by overwrite.
"""
from __future__ import annotations

from typing import NamedTuple

from . import handle_syntax as syntax
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .guarded_events import _check
from .structure import SyntaxIndexExhausted, enclosing, position


class _Effect(NamedTuple):
    role: str
    slot: int
    sites: tuple


class _Summary(NamedTuple):
    effects: tuple[_Effect, ...]
    returned: int | None
    depth: int


def _bounded(test, message):
    if not test:
        raise Exhausted(message)


class _Analysis:
    def __init__(self, callers, file, lang, owner, options):
        self.resolver, self.file, self.lang = callers.resolver, file, lang
        self.functions = syntax.module(callers.ev, file, lang, owner)
        self.roles = {options[r]: r for r in ("acquire", "release", "use")}
        for name, role in self.roles.items():
            _check(name in self.functions and self.functions[name] != owner,
                   "expected distinct local marker declarations")
            syntax.marker(self.functions[name], lang, role)
        self.active = {owner}
        self.summaries = {}
        self.work = 0
        self.states = []
        self.events = []
        self.sites = 0

    def charge(self, n=1):
        self.work += n
        _bounded(self.work <= 8192, "handle work limit exceeded")

    def local(self, node):
        key = syntax.identifier(node, self.lang)
        _check(key.decode("ascii") not in self.functions, "shadowed handle function")
        return key

    def read(self, env, node):
        key = self.local(node)
        _check(key in env, "expected a previously bound handle")
        return env[key]

    def invoke(self, node, env, *, value, root=False):
        self.charge()
        key, args = syntax.call(node, self.lang)
        name = key.decode("ascii")
        _check(name in self.functions, "expected a same-file handle function")
        target = self.resolver.resolve(self.file, node)
        _check(target.file == self.file and target.unit == self.functions[name]
               and len(args) == len(target.params) and tuple(args) == tuple(target.arguments),
               "ambiguous handle call")
        role = self.roles.get(name)
        if role == "acquire":
            _check(root and value and len(args) == 1, "expected a local acquisition")
            syntax.request(args[0])
            idx = len(self.states)
            _bounded(idx < 32, "handle acquisition limit exceeded")
            self.states.append("live")
            return _Summary((_Effect(role, idx, (node,)),), idx, 0)
        actual = tuple(self.read(env, arg) for arg in args)
        if role:
            _check(not value and len(actual) == 1, "expected a marker statement")
            return _Summary((_Effect(role, actual[0], (node,)),), None, 0)
        summary = self.summary(target.unit, value)
        self.charge(sum(1 + len(item.sites) for item in summary.effects))
        events = tuple(_Effect(item.role, actual[item.slot], (node,) + item.sites)
                       for item in summary.effects)
        result = None if summary.returned is None else actual[summary.returned]
        return _Summary(events, result, summary.depth)

    def evaluate(self, expr, env, *, value, root=False):
        if value and expr.type == "identifier":
            return _Summary((), self.read(env, expr), 0)
        return self.invoke(expr, env, value=value, root=root)

    def summary(self, fn, value):
        _check(fn not in self.active, "recursive handle helper")
        key = fn, value
        if key in self.summaries:
            result = self.summaries[key]
            _bounded(len(self.active) - 1 + result.depth <= 6, "handle call depth exceeded")
            return result
        _bounded(len(self.active) <= 6, "handle call depth exceeded")
        _bounded(len(self.active) + len(self.summaries) <= 16, "handle helper limit exceeded")
        self.active.add(fn)
        params, rows, returned = syntax.procedure(fn, self.lang, value)
        env = {self.local(node): i for i, node in enumerate(params)}
        _check(len(env) == len(params), "duplicate formal")
        effects = []
        depth = 1
        for stmt in rows:
            self.charge()
            dest, expr, mode = syntax.statement(stmt, self.lang)
            result = self.evaluate(expr, env, value=dest is not None)
            effects.extend(result.effects)
            depth = max(depth, 1 + result.depth)
            _bounded(len(effects) <= 96, "handle effect limit exceeded")
            if dest is not None:
                label = self.local(dest)
                _check(mode != "assign" and label not in env, "expected a fresh helper local")
                env[label] = result.returned
        projection = None
        if returned is not None:
            out = self.evaluate(returned, env, value=True)
            effects.extend(out.effects)
            _bounded(len(effects) <= 96, "handle effect limit exceeded")
            depth = max(depth, 1 + out.depth)
            projection = out.returned
        self.active.remove(fn)
        self.summaries[key] = _Summary(tuple(effects), projection, depth)
        return self.summaries[key]

    def emit(self, role, idx, sites, **fields):
        self.sites += len(sites)
        _bounded(self.sites <= 256 and len(self.events) < 96, "handle witness limit exceeded")
        if role == "release":
            self.states[idx] = "released"
        if role == "lost":
            self.states[idx] = "lost"
        self.events.append(dict(role=role, handle=idx, sites=[position(n) for n in sites], **fields))

    def solve(self, owner, node, model):
        params, rows, _ = syntax.procedure(owner, self.lang, False)
        reserved = {self.local(p) for p in params}
        _check(len(reserved) == len(params), "duplicate formal")
        env, slots, fixed = {}, {}, set()
        for stmt in rows:
            self.charge()
            dest, expr, mode = syntax.statement(stmt, self.lang)
            effect = self.evaluate(expr, env, value=dest is not None, root=True)
            for event in effect.effects:
                self.emit(*event)
            if expr == node:
                _check(dest is None and len(effect.effects) == 1 and effect.effects[0].role == "use"
                       and len(effect.effects[0].sites) == 1, "expected a direct use marker")
                selected = effect.effects[0].slot
                found = (self.states[selected] == "released" if model == "released-use"
                         else "lost" in self.states)
                return dict(complete=True, status="solved", comparison="present" if found else "absent",
                            selectedHandle=selected, handles=self.states, events=self.events,
                            summaries=len(self.summaries))
            if dest is None:
                continue
            label = self.local(dest)
            _check(label not in reserved and label not in fixed and (
                mode == "bind" or (mode == "assign") == (label in env)), "invalid handle rebind")
            if mode == "fixed":
                fixed.add(label)
            old = env.get(label)
            slot = slots.setdefault(label, len(slots))
            env[label] = effect.returned
            self.emit("bind", effect.returned, (dest, expr), slot=slot)
            if old is not None and old not in env.values() and self.states[old] == "live":
                self.emit("lost", old, (dest,), slot=slot)
        raise Unsupported("expected a selected top-level use marker")


def describe(callers, file, node, lang, *, contract):
    answer = dict(kind="handle-state", model=contract["model"], status="unsupported",
                  comparison="unknown", complete=False, reasons=[], handles=[], events=[],
                  assumptions=["explicit markers with fresh identities and by-value copies",
                               "direct, normally returning calls in one stable source module",
                               "through the selected use only, no external aliases or implicit releases"])
    try:
        owner = enclosing(node)
        analysis = _Analysis(callers, file, lang, owner, contract)
        answer.update(analysis.solve(owner, node, contract["model"]))
    except (Exhausted, IndexLimit, SyntaxIndexExhausted, RecursionError) as exc:
        answer.update(status="exhausted", reasons=[str(exc) or "handle nesting limit exceeded"])
    except (_Unknown, Unsupported, Unresolved) as exc:
        answer.update(reasons=[str(exc) or "unsupported handle protocol"])
    return answer


def brief(fact):
    """Use the same file as the selected call, omitting raw source and names."""
    model = fact["model"]
    found = fact["comparison"] == "present"
    selected, events = fact["selectedHandle"], fact["events"]
    witness = None
    if found:
        witness = next(e for e in events if (
            e["role"] == "lost" if model == "lost-reference"
            else e["role"] == "release" and e["handle"] == selected))
    idx = witness["handle"] if found else selected
    first = next(e for e in events if e["role"] == "acquire" and e["handle"] == idx)
    sites = []
    for event in (first, witness, events[-1]):
        if event is not None:
            point = event["sites"][-1]
            sites.append(dict(role=event["role"], handle=event["handle"], line=point["line"],
                              **point["byteOffset"]))
    return dict(selectedHandle=selected, handles=len(fact["handles"]), eventCount=len(events), sites=sites)
