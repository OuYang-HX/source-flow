"""Compare all output origins with one or two declared positional policies."""
from . import argument_dependency as origin


def unknown(reason):
    return dict(origin.unknown(reason), kind="argument-policy")


def bind(ev, file, node, obj):
    # Bind and copy both rows before analyzing a single source. Translate
    # only the shape of a query into an ordinary multi-root dependency plan.
    from .contracts import _array, _bind, _int, _require
    _require(obj.keys() <= {"entry", "entryFile", "selection", "conditions", "storage", "writes", "inputs", "allow", "baseline"}
             and "allow" in obj, "expected one permission mask per written output")
    allow = tuple(_int(x, 0, 255) for x in _array(obj["allow"], 8))
    baseline = (tuple(_int(x, 0, 255) for x in _array(obj["baseline"], 8))
                if "baseline" in obj else allow)
    _require(allow and len(allow) == len(baseline), "expected equal nonempty permission vectors")
    spec = {k: v for k, v in obj.items() if k not in {"allow", "baseline"}}
    spec.update(inputMask=1, outputMask=(1 << len(allow))-1)
    solve, request = _bind(ev, file, node, "argument_dependency", spec)
    return describe, (solve, request, allow, baseline)


def describe(service, file, node, lang, *, contract, _plans=None):
    solve, request, allow, baseline = contract
    proof = solve(service, file, node, lang, contract=request, _plans=_plans)
    if not proof["complete"]:
        return dict(proof, kind="argument-policy")
    if len(proof["arguments"]) != len(allow):
        return unknown("expected a permission for every output")
    if max(allow + baseline) >= 1 << (len(proof["parameters"]) + len(proof.get("staticFields", ()))):
        return unknown("permission references an undeclared entry slot")
    deps = proof["dependencies"]
    blocked = [d & ~a for d, a in zip(deps, allow, strict=True)]
    other = [d & ~b for d, b in zip(deps, baseline, strict=True)]
    disputed = [d & b for d, b in zip(blocked, baseline, strict=True)]
    # Keep the cached plan free of policy-specific state.
    result = {k: v for k, v in proof.items() if k not in {"inputMask", "outputMask"}}
    return dict(result, kind="argument-policy",
                comparison="present" if any(blocked) or any(other) else "absent",
                allow=list(allow), baseline=list(baseline), blocked=blocked, baselineBlocked=other,
                disputed=disputed, assumptions=[*proof["assumptions"],
                    "each output must satisfy both supplied positional permissions"])
