"""Opt-in, exact entry counts and polynomial degrees for a restricted loop nest."""
from .decision_errors import Exhausted, Unsupported
from .loop_syntax import recognize
from .nest_counts import entry_polynomials, evaluate
from .structure import position


def size_limit(language):
    # One increment beyond the largest included counter must always fit.
    return 32766 if language in {"c", "cpp"} else 1_000_000


def _assumptions(lang):
    result = ["well-formed program", "ordinary execution from function entry",
              "nonnegative integer parameter within the stated domain"]
    if lang == "python":
        result.extend(["builtin int argument", "standard Python range"])
    elif lang in {"javascript", "typescript", "tsx", "arkts"}:
        result.append("primitive Number argument")
    elif lang in {"c", "cpp"}:
        result.append("no preprocessor effects")
    elif lang == "go":
        result.append("predeclared int")
    return result


def _plan(unit, node):
    # This fact has one entry per function. Retain only immutable syntax facts,
    # never an answer for a particular size, limit, or result object.
    plan = getattr(unit, "_loop_work", None)
    if plan is None or plan[0] != node:
        locations = []
        bounds = recognize(unit.lang, node, locations=locations)
        last, total = entry_polynomials(bounds)
        plan = unit._loop_work = (node, bounds, tuple(locations), last, total)
    return plan[1:]


def describe(flow, file, node, unit, *, contract=None):
    """An explicit contract instantiates the symbolic count without unrolling."""
    result = dict(kind="loop-work", complete=False, status="unsupported", reasons=[],
                  comparison="unknown", assumptions=[], evidence=[])
    try:
        bounds, locations, poly, total = _plan(unit, node)
    except (Unsupported, Exhausted) as issue:
        result.update(reasons=[str(issue)], status=issue.reason.value)
        return result
    result.update(complete=True, status="solved", depth=len(bounds), degree=len(poly)-1, totalDegree=len(total)-1,
                  basis="binomial", coefficients=[str(a) for a in poly],
                  totalCoefficients=[str(a) for a in total],
                  domain=dict(min=0, max=size_limit(unit.lang)),
                  assumptions=_assumptions(unit.lang), comparison="unrequested")
    for index, ((kind, x, inclusive), (loop, var, stop)) in enumerate(zip(bounds, locations, strict=True)):
        evidence = dict(file=file, role="outer-loop" if not index else "inner-loop",
                        index=index, bound=kind, inclusive=inclusive, **position(loop),
                        declaration=position(var), upper=position(stop))
        if kind == "index":
            evidence["dependsOn"] = x
        result["evidence"].append(evidence)
    if contract is not None:
        size, maximum = contract
        if size is None:
            amount = len(total) - 1
            result["metric"] = "total-degree"
        else:
            amount = evaluate(poly, size)
            result.update(metric="innermost-entries", count=str(amount),
                          totalCount=str(evaluate(total, size)))
        result["comparison"] = "exceeded" if amount > maximum else "within"
    return result
