"""Opt-in single-fact decisions with per-item failures and bounded local sharing."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from itertools import groupby, islice

from .observation_names import OBSERVATIONS
from .decision_errors import (Exhausted, ExpectedIssue, InvalidInput, InvalidSource,
                              Reason, Unsupported, strict_decisions)


@dataclass(frozen=True, slots=True, repr=False)
class Request:
    """One fact, one half-open UTF-8 byte selection and an optional JSON contract."""

    file: str
    start: int
    end: int
    fact: str
    contract: dict | None = None


@dataclass(frozen=True, slots=True, repr=False)
class Decision:
    """A complete answer may still be conditional or a negative conclusion."""

    reason: Reason
    answer: dict | None = None
    diagnostics: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        """Return detached, JSON-compatible output without serializing a request."""
        from .inspection import _detach
        return dict(reason=self.reason.value, answer=_detach(self.answer), diagnostics=list(self.diagnostics))


_LIMIT = 2048
_EVENT_FACTS = frozenset({"event_order", "event_protocol", "guarded_events", "alias_events", "event_balance"})
_TRANSFERS = frozenset({"input_transfer", "transfer_graph"})
_STATUS_FACTS = frozenset({"local_assertions", "finite_assertions", "stable_constraints",
                           "loop_work", "sequence_state", "argument_sources", "truth", "sql_indexes", "routine_profile", "call_contexts",
                           *OBSERVATIONS, "object_paths"})
_REQUIRED = frozenset({"boolean_outcomes", "call_totals", "source_complexity", "routine_profile", "receiver_identity", "call_contexts", *OBSERVATIONS, *_TRANSFERS})


def _validate(item, valid):
    if not isinstance(item, Request):
        raise InvalidInput("expected Request")
    if (type(item.file) is not str or not item.file or type(item.start) is not int
            or type(item.end) is not int or not 0 <= item.start < item.end):
        raise InvalidInput("expected a nonempty byte selection")
    if type(item.fact) is not str or item.fact not in valid:
        raise InvalidInput("expected one supported fact name")
    if item.contract is None:
        if item.fact in _REQUIRED:
            raise InvalidInput("expected a contract for this fact")
    elif type(item.contract) is not dict:
        raise InvalidInput("expected a contract object")


def _resolve(ev, item):
    file = item.file
    if file not in ev._roots:
        if file not in ev._errors:
            raise InvalidInput("source not provided")
        if file in ev._invalid_sources:
            raise InvalidSource(ev._errors[file])
        raise Unsupported(ev._errors[file])
    node = ev.exact_node(file, item.start, item.end)
    if node is None:
        raise InvalidInput("no exact node")
    return node


def _answer(row, fact):
    part = row["facts"][fact]
    if type(part["complete"]) is not bool:
        raise TypeError("fact must declare completeness")
    if fact in _TRANSFERS or (fact in _STATUS_FACTS and "status" in part):
        status = Reason(part["status"])
        if (status not in {Reason.SOLVED, Reason.UNSUPPORTED, Reason.EXHAUSTED}
                or part["complete"] != (status == Reason.SOLVED)):
            raise TypeError("inconsistent decision status")
        return Decision(status, row, tuple(part["reasons"]))
    if part["complete"]:
        return Decision(Reason.SOLVED, row)
    # A legacy abstention does not encode the cause in a machine-readable way.
    # It is never upgraded to a proof, classified by text or silently omitted.
    return Decision(Reason.INDETERMINATE, row, tuple(part.get("reasons", ())))


def _value_file(item):
    if (type(item) is Request and item.contract is None and type(item.fact) is str
            and item.fact == "value" and type(item.file) is str and item.file):
        return item.file
    return None


def _prepare(view, items, nodes, answers, valid):
    """Try each adjacent value run once. Leave failures to the ordinary item path."""
    from .structure import FUNCTIONS

    if len(items) < 2:
        for item in items:
            yield item, {}
        return
    for file, run in groupby(items, _value_file):
        group = list(run)
        if not file or len(group) == 1:
            ready = {}
            for item in group:
                yield item, ready
            continue

        start = 0
        while start < len(group):
            pending = {}
            stop = start
            while stop < len(group):
                item = group[stop]
                try:
                    _validate(item, valid)
                    key = file, item.start, item.end
                    if key not in nodes:
                        nodes[key] = _resolve(view.evaluator, item)
                except (ExpectedIssue, RecursionError):
                    break
                if nodes[key].type in FUNCTIONS:
                    # Return-site summaries can issue nested string queries.
                    break
                if (key, "value") not in answers:
                    pending[key] = nodes[key]
                stop += 1

            ready = {}
            if len(pending) > 1:
                try:
                    rows = view._render(file, list(pending.values()), ("value",), probe=True)
                    ready = dict(zip(pending, rows, strict=True))
                except (ExpectedIssue, RecursionError):
                    pass
            for index in range(start, stop):
                yield group[index], ready
            if stop < len(group):
                # Finish this boundary individually before probing the next run.
                yield group[stop], {}
            start = stop + 1


def _event_decision(view, item, node, previous, plans):
    from .contracts import _assess_bound, _bind
    from .inspection import _detach

    # Bind and type-check every request before comparing it. Only the
    # immutable event dataclasses (including file and exact node) are
    # eligible. Some guarded options select a different implementation
    # with the same ProtocolContract, so they must also distinguish keys.
    name, obj = item.fact, item.contract
    describe, bound = _bind(view.evaluator, item.file, node, name, obj)
    key = name, bound, "comparison" in obj, "booleanInputs" in obj
    prior = previous.get(key)
    if prior is not None:
        return Decision(prior.reason, _detach(prior.answer), prior.diagnostics)
    row = _assess_bound(view, item.file, node, name, obj, describe, bound, plans)
    decision = _answer(row, name)
    if decision.reason is Reason.SOLVED and len(previous) < 32:
        previous[key] = decision
    return decision


def _pair_group(q):
    contract = q.contract
    if (type(contract) is dict and type(contract.get("scope")) is str and contract["scope"]=="arguments"
            and type(contract.get("entry")) is str and type(contract.get("observer")) is str):
        return q.file, q.fact, contract["entry"], contract["observer"]


def _observations(items):
    """Limit setup and retention to selections that could share work.

    Only read plain typed fields. A rejected request is still validated and
    diagnosed in its original position, independently of this cheap filter.
    """
    seen, repeated = set(), set()
    for q in items:
        if (type(q) is not Request or type(q.fact) is not str or type(q.file) is not str
                or type(q.contract) is not dict or type(q.start) is not int or type(q.end) is not int):
            continue
        if q.fact in ("value_schema", "text_acceptance", "text_shape", "text_structure", "input_influence", "argument_dependency", "argument_policy"):
            key = q.file, q.start, q.end
        elif q.fact == "handle_state":
            key = q.file
        elif q.fact == "object_paths" and (group := _pair_group(q)) is not None:
            key = group
        elif q.fact=="call_contexts" and q.contract.get("model") in ("exception-escape","entry","entry-use","entry-declaration"):
            key = q.file, q.fact
        else:
            continue
        if key in seen:
            repeated.add(key)
        seen.add(key)
    return repeated


def decide_many(view, requests: Iterable[Request], *, _alignment=None) -> list[Decision]:
    """Preserve order, validate each contract separately and share only within this call.

    Reject a batch longer than 2048 before any analysis. Materialize outside
    the strict context so exceptions from the caller's iterator stay visible.
    """
    from .contracts import assess_node
    from .inspection import FACTS, _detach

    items = list(islice(requests, _LIMIT + 1))
    if len(items) > _LIMIT:
        raise Exhausted("inspection query limit exceeded")
    ev = view.evaluator
    nodes = {}
    answers = {}
    events = plans = observations = repeated = recognizers = None
    decisions = []
    with strict_decisions():
        for item, ready in _prepare(view, items, nodes, answers, FACTS):
            try:
                _validate(item, FACTS)
                name, key = item.fact, (item.file, item.start, item.end)
                memo = key, name
                if item.contract is None and memo in answers:
                    previous = answers[memo]
                    decision = Decision(previous.reason, _detach(previous.answer), previous.diagnostics)
                elif name=="sql_output_segments" and item.contract is not None and item.file in ev._sql_fragments:
                    result = view.assess(*key,fact=name,contract=item.contract)
                    if "byteOffset" not in result:
                        raise InvalidSource(ev.source_error(item.file))
                    decision = _answer(result,name)
                elif name == "sql_projection" and item.file in ev._sql_fragments:
                    if item.contract is not None:
                        raise InvalidInput("this fact does not take a contract")
                    result = view.at(*key, facts=name)
                    if "byteOffset" not in result:
                        raise InvalidSource(ev.source_error(item.file))
                    answers[memo] = decision = _answer(result, name)
                else:
                    if key not in nodes:
                        nodes[key] = _resolve(ev, item)
                    node = nodes[key]
                    if item.contract is not None:
                        if len(items) > 1 and name in _EVENT_FACTS and type(item) is Request:
                            if events is None:
                                events, plans = {}, {}
                            decision = _event_decision(view, item, node, events, plans)
                        elif _alignment is not None:
                            from functools import partial
                            from .contracts import _assess_bound, _bind
                            # The paired reviewer uses the very same validation,
                            # solver and budget, with a private equality table.
                            describe, bound = _bind(ev, item.file, node, name, item.contract)
                            if name == "boolean_outcomes":
                                if item.contract.get("inputs") not in ("parameters", "columns"):
                                    raise InvalidInput("alignment requires derived Boolean inputs")
                            elif name == "argument_language":
                                if bound.get("joins")!="paths":
                                    raise InvalidInput("alignment requires joined text paths")
                            elif name == "input_influence":
                                from .input_influence import CASE_MODELS
                                if bound.get("model") not in ("text", "length", "symbol", "structure", *CASE_MODELS):
                                    raise InvalidInput("alignment requires a finite text observation")
                            elif name != "argument_sources" or item.contract.get("choices") != "composed-text":
                                raise InvalidInput("alignment requires the composed-text contract")
                            # Observation answers detach at the contract boundary.
                            # Associate the private groups with the final public
                            # fact, never with the transient solver dictionary.
                            projected = [] if name in ("input_influence","argument_language") else None
                            solver = partial(describe, alignment=projected.append if projected is not None else _alignment)
                            row = _assess_bound(view, item.file, node, name, item.contract, solver, bound)
                            if projected and row["facts"][name]["complete"]:
                                _alignment.record(row["facts"][name], *projected.pop())
                            decision = _answer(row, name)
                        elif (len(items) > 1 and type(item) is Request
                              and (name in ("value_schema", "text_acceptance", "text_shape", "text_structure", "handle_state", "input_influence",
                                            "argument_dependency", "argument_policy")
                                   or name=="object_paths" and _pair_group(item) is not None
                                   or name=="call_contexts" and type(item.contract) is dict
                                   and item.contract.get("model") in ("exception-escape","entry","entry-use","entry-declaration"))):
                            if repeated is None:
                                repeated = _observations(items)
                            if name not in ("text_acceptance","value_schema") and (
                                    _pair_group(item) if name == "object_paths" else
                                    item.file if name == "handle_state" else
                                    (item.file,name) if name=="call_contexts" else key) not in repeated:
                                row = assess_node(view, item.file, node, name, item.contract)
                            else:
                                from functools import partial
                                from .contracts import _assess_bound, _bind
                                # Bind even on hits. No snapshot state or private
                                # text survives the end of this batch.
                                if name == "text_acceptance" and recognizers is None:
                                    recognizers = {}
                                describe, bound = _bind(ev, item.file, node, name, item.contract,
                                                        recognizers=recognizers)
                                if observations is None:
                                    observations = {"finite": {}, "handle_state": {}, "argument_dependency": {},
                                                    "value_schema": {}, "schemas": {}, "call_contexts": {},
                                                    "object_paths": {}}
                                group = "argument_dependency" if name == "argument_policy" else name
                                group = group if group in observations else "finite"
                                # A single-use site may still share a word grammar,
                                # but does not need a private text partition retained.
                                if name == "value_schema":
                                    solver = partial(describe, _schemas=observations["schemas"],
                                                     _plans=observations[group] if key in repeated else None)
                                elif name == "text_acceptance" and key not in repeated:
                                    solver = describe
                                else:
                                    solver = partial(describe, _plans=observations[group])
                                row = _assess_bound(view, item.file, node, name, item.contract, solver, bound)
                            decision = _answer(row, name)
                        else:
                            row = assess_node(view, item.file, node, name, item.contract)
                            decision = _answer(row, name)
                    else:
                        row = ready[key] if key in ready else view._render(item.file, [node], (name,))[0]
                        answers[memo] = decision = _answer(row, name)
            except ExpectedIssue as problem:
                decision = Decision(problem.reason, diagnostics=(str(problem),))
            except RecursionError:
                decision = Decision(Reason.EXHAUSTED, diagnostics=("nesting limit exceeded",))
            decisions.append(decision)
    return decisions
