"""Demand-driven effects on explicit, opaque handles in a straight-line prefix.

Summaries map events and an optional return to formals or local view
creations. Each invocation substitutes its own actuals and materializes
fresh views. Only the outer function can acquire a new root.
"""
from __future__ import annotations

from typing import NamedTuple

from . import handle_disposition as disposition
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


class _Derived(NamedTuple):
    role: str
    slot: int
    sites: tuple
    parent: int


class _Summary(NamedTuple):
    effects: tuple[_Effect | _Derived, ...]
    returned: int | None
    depth: int


def _bounded(test, message):
    if not test:
        raise Exhausted(message)


def _extra(options):
    if options["model"] == "views":
        from .handle_views import EXTRA
        return tuple((k, options[k]) for k in ("derive", *EXTRA[options["check"]]))
    if options["model"] == "typestate":
        from .handle_typestate import extra
        return extra(options)
    return tuple((k, options[k]) for k in disposition.EXTRA.get(options["model"], ()))


class _Analysis:
    def __init__(self, callers, file, lang, owner, options, *, plans=None):
        self.resolver, self.file, self.lang = callers.resolver, file, lang
        if plans is not None and "classify" in options:
            self.functions, checked = syntax.marker_table(callers.ev, file, lang, owner, plans)
        else:
            self.functions, checked = syntax.module(callers.ev, file, lang, owner), None
        self.roles = {options[r]: r for r in ("acquire", "release", "use")}
        self.roles.update((name, role) for role, name in _extra(options))
        self.costs = [] if options["model"] == "peak-cost" else None
        self.views = options["model"] == "views"
        self.external = set(self.roles)-self.functions.keys() if options["model"]=="release-exit" else ()
        for name, role in self.roles.items():
            if name in self.external:
                continue
            _check(name in self.functions and self.functions[name] != owner,
                   "expected distinct local marker declarations")
            if checked is None:
                syntax.marker(self.functions[name], lang, "acquire" if role in disposition.ACQUIRE or role=="derive" else role)
            else:
                syntax.check_marker(self.functions[name], lang, role in disposition.ACQUIRE or role=="derive", checked)
        self.active = {owner}
        self.summaries = {}
        self.work = 0
        self.states = []
        self.events = []
        self.sites = 0
        params, self.rows, _ = syntax.procedure(owner, lang, False)
        self.reserved = {self.local(p) for p in params}
        _check(len(self.reserved) == len(params), "duplicate formal")
        self.env, self.slots, self.fixed = {}, {}, set()
        self.cursor = 0
        self.observed = {}

    def charge(self, n=1):
        self.work += n
        _bounded(self.work <= 8192, "handle work limit exceeded")

    def local(self, node):
        key = syntax.identifier(node, self.lang)
        _check(key.decode("ascii") not in self.functions and key.decode("ascii") not in self.external,
               "shadowed handle function")
        return key

    def read(self, env, node):
        key = self.local(node)
        _check(key in env, "expected a previously bound handle")
        return env[key]

    def _view_slot(self, root, ordinal):
        if not root:
            # Nonnegative indices name parameters. The one's complement of
            # the creation's event ordinal is local to the current summary.
            return ~ordinal
        idx = len(self.states)
        _bounded(idx < 32, "handle acquisition limit exceeded")
        self.states.append("live")
        return idx

    def _instantiate(self, summary, actual, node, root, base):
        """Rename symbolic creations while retaining the exact event order."""
        made = {}
        output = []
        def project(slot):
            if slot >= 0:
                return actual[slot]
            _check(slot in made, "view used before its creation")
            return made[slot]
        for item in summary.effects:
            sites = (node,) + item.sites
            if isinstance(item, _Derived):
                parent = project(item.parent)
                idx = self._view_slot(root, base+len(output))
                made[item.slot] = idx
                output.append(_Derived(item.role, idx, sites, parent))
            else:
                output.append(_Effect(item.role, project(item.slot), sites))
        result = None if summary.returned is None else project(summary.returned)
        return _Summary(tuple(output),result,summary.depth)

    def invoke(self, node, env, *, value, root=False, base=0):
        self.charge()
        key, args = syntax.call(node, self.lang)
        name = key.decode("ascii")
        if name not in self.external:
            _check(name in self.functions, "expected a same-file handle function")
            target = self.resolver.resolve(self.file, node)
            _check(target.file == self.file and target.unit == self.functions[name]
                   and len(args) == len(target.params) and tuple(args) == tuple(target.arguments),
                   "ambiguous handle call")
        role = self.roles.get(name)
        if role in disposition.ACQUIRE:
            _check(root and value and (len(args)==1 or name in self.external and not args),
                   "expected a local acquisition")
            if args:
                syntax.request(args[0])
            idx = len(self.states)
            _bounded(idx < 32, "handle acquisition limit exceeded")
            self.states.append("live")
            if self.costs is not None:
                self.costs.append(int(args[0].text))
            return _Summary((_Effect(role, idx, (node,)),), idx, 0)
        actual = tuple(self.read(env, arg) for arg in args)
        if role == "derive":
            _check(value and len(actual)==1, "expected a view of a bound drawing")
            idx = self._view_slot(root,base)
            return _Summary((_Derived(role, idx, (node,), actual[0]),), idx, 0)
        if role:
            _check(not value and len(actual) == 1, "expected a marker statement")
            return _Summary((_Effect(role, actual[0], (node,)),), None, 0)
        summary = self.summary(target.unit, value)
        self.charge(sum(1 + len(item.sites) for item in summary.effects))
        if self.views and summary.effects:
            return self._instantiate(summary, actual, node, root, base)
        events = tuple(_Effect(item.role, actual[item.slot], (node,) + item.sites)
                       for item in summary.effects)
        result = None if summary.returned is None else actual[summary.returned]
        return _Summary(events, result, summary.depth)

    def evaluate(self, expr, env, *, value, root=False, base=0):
        if value and expr.type == "identifier":
            return _Summary((), self.read(env, expr), 0)
        return self.invoke(expr, env, value=value, root=root, base=base)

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
            result = self.evaluate(expr, env, value=dest is not None, base=len(effects))
            effects.extend(result.effects)
            depth = max(depth, 1 + result.depth)
            _bounded(len(effects) <= 96, "handle effect limit exceeded")
            if dest is not None:
                label = self.local(dest)
                _check(mode != "assign" and label not in env, "expected a fresh helper local")
                env[label] = result.returned
        projection = None
        if returned is not None:
            out = self.evaluate(returned, env, value=True, base=len(effects))
            effects.extend(out.effects)
            _bounded(len(effects) <= 96, "handle effect limit exceeded")
            depth = max(depth, 1 + out.depth)
            projection = out.returned
        self.active.remove(fn)
        self.summaries[key] = _Summary(tuple(effects), projection, depth)
        return self.summaries[key]

    def emit(self, role, idx, sites, parent=None, **fields):
        if role == "derive":
            fields["parent"] = parent
        self.sites += len(sites)
        _bounded(self.sites <= 256 and len(self.events) < 96, "handle witness limit exceeded")
        if role.startswith("step"):
            fields["operation"] = int(role[4:])
            role = "transition"
        if role in disposition.RELEASE:
            self.states[idx] = "released"
        if role == "acquire" and self.costs is not None:
            fields["units"] = self.costs[idx]
        if role == "lost":
            self.states[idx] = "lost"
        self.events.append(dict(role=role, handle=idx, sites=[position(n) for n in sites], **fields))

    def answer(self, node, options):
        selected, states, count, summaries, at_end = self.observed[node]
        events = self.events[:count]
        if options["model"] == "views":
            from .handle_views import assess
            found, fields, witness = assess(options["check"], events)
        elif options["model"] == "typestate":
            from .handle_typestate import assess, machine
            found, fields, witness = assess(machine(options), events)
        else:
            found, fields, witness = disposition.assess(options["model"], states, events, at_end=at_end,
                                                         maximum=options.get("maximum"))
        if witness is not None:
            fields["witnessEvent"] = witness
        return dict(complete=True, status="solved", comparison="present" if found else "absent",
                    selectedHandle=selected, handles=states, events=events, summaries=summaries, **fields)

    def advance(self, stmt, *, arm=False):
        """Execute one ordinary statement, sharing helper and identity semantics."""
        env, slots, fixed = self.env, self.slots, self.fixed
        self.charge()
        dest, expr, mode = syntax.statement(stmt, self.lang)
        effect = self.evaluate(expr, env, value=dest is not None, root=True)
        for event in effect.effects:
            self.emit(*event)
        if (dest is None and len(effect.effects) == 1 and effect.effects[0].role in ("use", *disposition.RELEASE)
                and len(effect.effects[0].sites) == 1):
            # Only immutable evidence prefixes are shared. State and the
            # number of summaries must be as they were at this exact observation.
            self.observed[expr] = (effect.effects[0].slot, list(self.states), len(self.events),
                                   len(self.summaries), self.cursor == len(self.rows))
        if dest is None:
            return expr
        label = self.local(dest)
        _check(not arm or label in env and mode in ("assign", "bind"),
               "expected an existing outer binding in a handle branch")
        _check(label not in self.reserved and label not in fixed and (
            mode == "bind" or (mode == "assign") == (label in env)), "invalid handle rebind")
        if mode == "fixed":
            fixed.add(label)
        old = env.get(label)
        slot = slots.setdefault(label, len(slots))
        env[label] = effect.returned
        self.emit("bind", effect.returned, (dest, expr), slot=slot)
        if old is not None and old not in env.values() and self.states[old] == "live":
            self.emit("lost", old, (dest,), slot=slot)
        return expr

    def solve(self, node, options):
        if node in self.observed:
            return self.answer(node, options)
        while self.cursor < len(self.rows):
            stmt = self.rows[self.cursor]
            self.cursor += 1
            if self.advance(stmt) == node:
                _check(node in self.observed, "expected a direct observation marker")
                return self.answer(node, options)
        raise Unsupported("expected a selected top-level observation marker")


def describe(callers, file, node, lang, *, contract, _plans=None):
    answer = dict(kind="handle-state", model=contract["model"], status="unsupported",
                  comparison="unknown", complete=False, reasons=[], handles=[], events=[],
                  assumptions=["explicit markers with fresh identities and by-value copies",
                               "direct, normally returning calls in one stable source module",
                               "through the selected use only, no external aliases or implicit releases"])
    model = contract["model"]
    release = model in disposition.RELEASE_MODELS
    if model == "views":
        from .handle_views import COHORTS, NOTE
        answer["check"] = contract["check"]
        release = contract["check"].startswith("release-")
    if release:
        answer["assumptions"][-1] = "through the selected release, no external aliases or implicit releases"
    assumption = {
        "typestate": "the supplied total transition table describes the complete marker effects per identity",
        "uncleared-release": "fresh blank handles, each use writes and each clear erases all contents",
        "outstanding-end": "the final use is a checkpoint at normal exit, every acquisition must be released",
        "wrong-family": "each release belongs to exactly one declared acquisition family",
        "peak-cost": "request counts as cost until release, including after losing the final binding",
    }.get(model)
    if model == "views":
        answer["assumptions"].append(NOTE)
        if contract["check"] in COHORTS:
            answer["assumptions"].append("views survive loss of a name, withdrawal revokes just one identity")
            if contract["check"] == "prior-views":
                answer["assumptions"].append("only views issued before the last mark on this owner are required to end")
    if assumption:
        answer["assumptions"].append(assumption)
    try:
        # Reject a mismatching direct name before checking out a valid plan.
        # A match proves nothing. The full syntax, arguments and resolution
        # checks still run on the observation and on all preceding effects.
        _, name = syntax.callee(node)
        terminals = disposition.RELEASE if release else ("use",)
        marker = name.decode("ascii")
        observation = any(contract.get(role) == marker for role in terminals)
        if "classify" in contract and not observation:
            from .handle_markers import classify
            answer.update(classify(callers, file, lang, node, contract, marker, _plans))
            return answer
        _check(observation, "expected a direct observation marker")
        owner = enclosing(node)
        if "branches" in contract:
            from .conditional_handles import solve, ASSUMPTION
            answer.update(branches=contract["branches"])
            answer["assumptions"].append(ASSUMPTION)
            answer.update(solve(callers, file, lang, owner, node, contract, plans=_plans))
            return answer
        extra = _extra(contract)
        key = file, owner, contract["acquire"], contract["release"], contract["use"], extra, model == "peak-cost"
        # Check a plan out of the batch before mutating it. A failure, even
        # after many successful observations, can never expose partial state.
        analysis = _plans.pop(key, None) if _plans is not None else None
        if analysis is None or (node not in analysis.observed
                                and node.start_byte < analysis.rows[analysis.cursor - 1].end_byte):
            analysis = _Analysis(callers, file, lang, owner, contract, plans=_plans)
        answer.update(analysis.solve(node, contract))
        if _plans is not None:
            if len(_plans) >= 4:
                _plans.pop(next(iter(_plans)))
            _plans[key] = analysis
    except (Exhausted, IndexLimit, SyntaxIndexExhausted, RecursionError) as exc:
        answer.update(status="exhausted", reasons=[str(exc) or "handle nesting limit exceeded"])
    except (_Unknown, Unsupported, Unresolved) as exc:
        answer.update(reasons=[str(exc) or "unsupported handle protocol"])
    return answer


def brief(fact):
    """Use the same file as the selected call, omitting raw source and names."""
    if fact.get("comparison") == "support":
        proof = fact["marker"]
        return dict(role=proof["role"], declarationLine=proof["declaration"]["line"],
                    **({"check":fact["check"]} if fact["model"]=="views" else {}))
    if fact["model"]=="keyed":
        from .keyed_review import brief as compact
        return compact(fact)
    if fact["model"]=="release-exit":
        from .handle_exits import brief as compact
        return compact(fact)
    if "branches" in fact:
        from .conditional_handles import brief as compact
        return compact(fact)
    model = fact["model"]
    found = fact["comparison"] == "present"
    selected, events = fact["selectedHandle"], fact["events"]
    witness = None
    idx = selected
    if found:
        if model == "outstanding-end":
            idx = fact["outstanding"][0]
        elif model == "lost-reference":
            witness = next(e for e in events if e["role"] == "lost")
            idx = witness["handle"]
        elif model == "released-use":
            witness = next(e for e in events if e["role"] == "release" and e["handle"] == selected)
        elif model == "peak-cost":
            idx = events[fact["witnessEvent"]]["handle"]
        elif "witnessEvent" in fact:
            witness = events[fact["witnessEvent"]]
    if model == "views":
        idx = fact["selectedOwner"]
    first = next(e for e in events if e["role"] in disposition.ACQUIRE and e["handle"] == idx)
    sites = []
    for event in (first, witness, events[-1]):
        if event is not None:
            point = event["sites"][-1]
            sites.append(dict(role=event["role"], handle=event["handle"], line=point["line"],
                              **point["byteOffset"]))
    result = dict(selectedHandle=selected, handles=len(fact["handles"]), eventCount=len(events), sites=sites)
    if model == "views":
        result.update(check=fact["check"], selectedOwner=idx, viewPath=list(fact["viewPath"]))
        if "pendingViews" in fact:
            result.update(liveViews=len(fact["liveViews"]), pendingViews=len(fact["pendingViews"]))
            if "markEvent" in fact:
                result["markLine"] = events[fact["markEvent"]]["sites"][-1]["line"]
    if model == "typestate":
        result.update(selectedState=fact["selectedState"], transitions=len(fact["history"])-1)
    return result
