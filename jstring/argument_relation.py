"""Relate complete integer argument tuples without splitting shared caller choices."""
from __future__ import annotations

from .argument_bounds import _Form, _Projection
from .argument_selection import require_argument
from .argument_sources import ArgumentSources, _CALL, _LANGUAGES, _Limit
from .callers import CallerIndexExhausted, CallerIndexUnavailable
from .component_locals import pending
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, arguments
from .event_order import _Unknown
from .named_callers import Search
from .snapshot_components import _Snapshot
from .structure import SyntaxIndexExhausted, enclosing, position

FORM_MODELS = ("linear","multiaffine")
AXES = {"index": ("index", "extent"), "window": ("start", "count", "extent"),
        "storage": ("count", "capacity"), "tail": ("count",)}


def unknown(reason):
    return dict(kind="argument-relation", status="unsupported", comparison="unknown",
                complete=False, reasons=[reason], nodes=[], assumptions=[])


def _formula(contract):
    if contract["model"] == "index":
        return (-1, 1), -1
    if contract["model"] == "window":
        return (-1, -1, 1), 0
    if contract["model"] == "tail":
        return (-contract["unit"],), contract["available"]-contract["extra"]
    return (-contract["unit"], 1), -contract["extra"]


def _measure(projection, roots, contract):
    # The endpoints of written expressions use the existing signed small-integer
    # model. Residuals are comparisons in mathematical integers, not source operations.
    weights, constant = _formula(contract)
    low, high = [32767] * len(roots), [-32767] * len(roots)
    worst, cases = None, []
    for forms in projection.vectors(roots):
        residual = _Form(constant, {})
        signs = []
        for i, (form, factor) in enumerate(zip(forms, weights, strict=True)):
            projection.spend(1 + len(form.coefficients) + len(residual.coefficients))
            a, b = form.endpoints(projection.parameter)
            signs.append(a >= 0)
            low[i], high[i] = min(low[i], a), max(high[i], b)
            residual = residual.combine("+", form.scaled(factor))
        left, right = projection.parameter
        value = residual.origin + sum(c * (left if c > 0 else right) for c in residual.coefficients.values())
        worst = value if worst is None else min(worst, value)
        cases.append([*signs, value >= 0])
    independent = constant + sum(c * (low[i] if c > 0 else high[i]) for i, c in enumerate(weights))
    minimum = min(*low, worst)
    numeric = dict(parameter=list(projection.parameter), minimumMargin=minimum,
                   ranges=[list(r) for r in zip(low, high)], residual=worst,
                   independentMinimum=min(*low, independent))
    return dict(comparison="absent" if minimum >= 0 else "present", callerCases=len(cases),
                tests=cases, numeric=numeric)


def solve(data,nodes,roots,contract):
    """Caller DAGs and ordinary SQL projections share the same integer domain."""
    model = contract["model"]
    bounds = (contract["minParameter"], contract["maxParameter"])
    if model in FORM_MODELS:
        from .inequalities import measure
        if model == "multiaffine":
            from .multiaffine import Projection, margin
            result = measure(Projection(data,nodes,bounds), roots, contract["forms"], margin=margin)
        else:
            result = measure(_Projection(data,nodes,bounds), roots, contract["forms"])
    else:
        result = _measure(_Projection(data,nodes,bounds), roots, contract)
        result["axes"] = [*AXES[model], "remaining"]
    if model in ("storage","tail"):
        result["numeric"].update(unit=contract["unit"], extra=contract["extra"])
    return result


def describe(callers, file, node, lang, *, contract):
    model = contract["model"]
    try:
        if lang not in _LANGUAGES or node.type not in _CALL:
            raise Unsupported("expected an entire positional call")
        if node.descendant_count > 4096 or node.end_byte - node.start_byte > 262144:
            raise Exhausted("argument relation call limit exceeded")
        args = tuple(arguments(node, lang))
        arity = len(contract["forms"][0])-1 if model in FORM_MODELS else len(AXES[model])
        if model == "tail":
            from . import argument_tail as suffix
            selected, tail = suffix.select(args, contract)
            contract = dict(contract, available=len(args)-contract["fixed"])
            args = (selected,)
        if len(args) != arity:
            raise Unsupported("unexpected number of positional arguments")
        require_argument(args[0], lang)
        owner = enclosing(node)
        if owner is None:
            raise Unsupported("expected a call inside a procedure")
        unit = callers.unit_for(owner, lang)
        query = _Snapshot(ArgumentSources(callers), file, unit)
        query.locals_pending = set()
        query.direct_names = query.eager = True
        query.search = Search(callers)
        query.excluded_calls = None
        if lang == "cpp":
            query.selected_operand = args
        roots, _ = query.trace_roots(args, True)
        pending(query)
        result = solve(callers.ev._data,query.nodes,roots,contract)
    except (Exhausted, CallerIndexExhausted, IndexLimit, SyntaxIndexExhausted, _Limit, RecursionError) as exc:
        return dict(unknown(str(exc) or "argument relation nesting limit exceeded"), status="exhausted")
    except (Unsupported, CallerIndexUnavailable, Unresolved, _Unknown) as exc:
        return unknown(str(exc) or "unsupported joint argument expression")
    answer = dict(result, kind="argument-relation", model=model, scope="snapshot-return-components",
                complete=True, status="solved", reasons=[], site=dict(file=file, **position(node)),
                indexUsed=query.indexed, invocations=query.invocations, openParameters=query.open_parameters,
                nodes=query.nodes, root=0, roots=list(roots),
                assumptions=["explicit positional tuple and independent integer box per open formal",
                             "direct name-preserving snapshot calls with the same tuple for all operands",
                             ("small signed multiaffine expressions with disjoint variable factors and single-assignment helper locals"
                              if model=="multiaffine" else
                              "small signed eager affine expressions and single-assignment helper locals"),
                             "no hidden writes, dynamic dispatch, overloads or control-flow feasibility claim"])
    if model == "tail":
        suffix.attach(answer, tail, contract)
    return answer
