"""Small deterministic state tables over explicit, per-identity marker traces."""
from .decision_errors import Unsupported


def _table(rows, second, allowed):
    if type(rows) is not list or not 1 <= len(rows) <= 8 or type(rows[0]) is not list:
        return False
    n = len(rows[0])
    return (type(second) is bool and 1 + int(second) <= n <= 8
            and type(allowed) is int and 0 <= allowed < (1 << n)
            and all(type(row) is list and len(row) == n and
                    all(type(v) is int and 0 <= v < n for v in row) for row in rows))


def bind(obj):
    from .call_contexts import _IDENTIFIER
    from .contracts import _require, _shape

    second = "otherAcquire" in obj
    markers = ("acquire", "use", "release") + (("otherAcquire",) if second else ())
    extra = tuple(k for k in ("branches", "classify") if k in obj)
    _shape(obj, "model", *markers, "allowed", "transitions", *extra)
    if "classify" in obj:
        _require(type(obj["classify"]) is str and obj["classify"] == "markers",
                 "expected an explicit marker classification")
    if "branches" in obj:
        _require(type(obj["branches"]) is str and obj["branches"] == "zero-tests",
                 "expected zero-tests on numeric formals")
    table = obj["transitions"]
    _require(type(table) is dict and 1 <= len(table) <= 8, "expected one to eight transition markers")
    names = [obj[k] for k in markers] + list(table)
    _require(all(type(n) is str and _IDENTIFIER.fullmatch(n) for n in names)
             and len(set(names)) == len(names), "expected distinct direct marker names")
    _require(_table(list(table.values()), second, obj["allowed"]),
             "expected a rectangular state table, valid successors and a permission mask")
    return dict(obj, transitions={k: list(table[k]) for k in sorted(table)})


def extra(options):
    pairs = (("otherAcquire", options["otherAcquire"]),) if "otherAcquire" in options else ()
    return pairs + tuple(("step" + str(i), name) for i, name in enumerate(options["transitions"]))


def machine(options):
    return dict(allowed=options["allowed"], second="otherAcquire" in options,
                transitions=[list(v) for v in options["transitions"].values()])


def assess(spec, events):
    """Recompute transitions from ordinal roles. Never publish marker spellings."""
    if (type(spec) is not dict or spec.keys() != {"allowed", "second", "transitions"}
            or not _table(spec["transitions"], spec["second"], spec["allowed"])):
        raise Unsupported("invalid state machine")
    if not events or events[-1]["role"] != "use":
        raise Unsupported("expected a direct observation marker")
    selected = events[-1]["handle"]
    rows = spec["transitions"]
    states, history = {}, []
    for i, event in enumerate(events):
        key, role = event["handle"], event["role"]
        if (role == "transition") != ("operation" in event):
            raise Unsupported("invalid transition evidence")
        if role in ("acquire", "otherAcquire"):
            if key in states or role == "otherAcquire" and not spec["second"]:
                raise Unsupported("invalid state origin")
            states[key] = int(role == "otherAcquire")
        elif role == "transition":
            op = event["operation"]
            if type(op) is not int or not 0 <= op < len(rows) or key not in states:
                raise Unsupported("transition lacks a live handle or table row")
            states[key] = rows[op][states[key]]
        else:
            if role in ("release", "lost"):
                if key not in states:
                    raise Unsupported("expected a live state at release")
                del states[key]
            elif role == "use":
                if key not in states:
                    raise Unsupported("observation lacks a live handle")
            elif role != "bind":
                raise Unsupported("unrecognized state event")
            continue
        if key == selected:
            history.append([i, states[key]])
    current = states[selected]
    fields = dict(machine=spec, selectedState=current, history=history)
    return not (spec["allowed"] & (1 << current)), fields, history[-1][0]


def signature(fact):
    """Require an exact, non-Boolean state witness even on negative answers."""
    found, fields, witness = assess(fact.get("machine"), fact["events"])
    path = fact.get("history")
    if (found or type(fact.get("selectedState")) is not int or fact["selectedState"] != fields["selectedState"]
            or type(fact.get("witnessEvent")) is not int or fact["witnessEvent"] != witness
            or type(path) is not list or len(path) != len(fields["history"]) or
            not all(type(pair) is list and len(pair) == 2 and all(type(x) is int for x in pair) for pair in path)
            or path != fields["history"]):
        raise Unsupported("inconsistent state witness")
    return "typestate", fields["machine"]
