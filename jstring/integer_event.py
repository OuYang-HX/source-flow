"""Opt-in integer events along the dependencies of one drawing argument."""
from copy import deepcopy
from .argument_steps import slice_steps
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .int_arithmetic import ABI, EVENTS, LIMIT, OPS, WIDTH, BOUNDS, event_mask
from .native_integer import Program
from .shape_schema import digest, need
from .structure import SyntaxIndexExhausted

ASSUMPTIONS = [
    "ordinary valid C or C++ source, no hidden operators or conversions, pure same-file helpers",
    "binary integers without padding, two's complement, char 8, short 16, int 32",
    "only value dependencies of the selected argument before observation parameter conversion",
    "a terminal nonportable conversion or invalid shift reports only the operation's input condition"]


def bind(obj):
    from .contracts import _shape, _require, _int
    _shape(obj, "model", "abi", "event", "index")
    _int(obj["index"], 0, 7)
    _require(obj["abi"] == ABI and type(obj["event"]) is str and obj["event"] in EVENTS,
             "expected the declared integer widths and an integer event")
    return describe, dict(obj)


def describe(callers, file, node, lang, *, contract, _plans=None):
    index, event = contract["index"], contract["event"]
    f = dict(kind="argument-policy", **contract, status="unsupported", comparison="unknown",
             complete=False, reasons=[], assumptions=list(ASSUMPTIONS))
    try:
        key = "integer-slice", file, node, lang, index
        plan = _plans.get(key) if _plans is not None else None
        if plan is None:
            run = Program(callers, file, node, lang)
            value = run.execute(run.owner, index=index)
            steps = slice_steps(run.history, value.step)
            plan = dict(site=_at(file,node), owner=_at(file,run.owner), argument=_at(file,run.args[index]),
                        steps=steps, calls=run.calls, sourceSteps=run.work, terminalOnly=value.number is None)
            if _plans is not None:
                if len(_plans) >= 8:
                    _plans.pop(next(iter(_plans)))
                _plans[key] = plan
        steps = plan["steps"]
        hits = [i for i in range(len(steps)) if event in event_mask(steps, i)]
        need(not plan["terminalOnly"] or hits and hits[-1] == len(steps) - 1,
             "the selected expression has no portable result for this question")
        f.update(**(deepcopy(plan) if _plans is not None else plan), occurrences=hits, complete=True,
                 status="solved", comparison="present" if hits else "absent")
        f["evidenceTag"] = digest(f)
    except (Exhausted, IndexLimit, SyntaxIndexExhausted, RecursionError) as exc:
        f.update(status="exhausted", reasons=[str(exc) or "integer evaluation limit exceeded"])
    except (Unsupported, _Unknown, Unresolved) as exc:
        f.update(reasons=[str(exc) or "unverified integer operation"])
    return f


def _verified_band(step, operands):
    kind, op, band = (step[k] for k in ("type","op","band"))
    need(kind in WIDTH and band in ("below","within","above"))
    if op == "convert":
        old, = operands
        need(kind != old)
        # A negative certificate must never use a nonportable signed result.
        need(band == "within" or kind[0] == "u" and
             (BOUNDS[old][0] < BOUNDS[kind][0] if band == "below" else BOUNDS[old][1] > BOUNDS[kind][1]))
        return
    need(kind in ("i32","u32"))
    if op in ("<<",">>"):
        need(operands[0] == kind and WIDTH[operands[1]] == 32 and band == "within")
        return
    need(all(v == kind for v in operands))
    if band != "within":
        need(kind == "u32" and op != "literal" and
             (band == "below" if op in ("-","negate") else band == "above"))


def verify(f, side, path):
    from .review_inputs import _member, _site
    from .review_observations import _point
    from .review_queue import _clear
    if f.get("comparison") == "present":
        return "integer-event", None
    try:
        index, event, steps, site = (f[k] for k in ("index","event","steps","site"))
        need(f["comparison"] == "absent" and f["complete"] is True and f["status"] == "solved"
             and f["reasons"] == [] and f["terminalOnly"] is False and f["occurrences"] == []
             and f["abi"] == ABI and event in EVENTS and f["assumptions"] == ASSUMPTIONS
             and type(index) is int and 0 <= index <= 7 and side["language"] in ("c","cpp")
             and _point(side,path) and _site(f["owner"]) and f["owner"]["file"] == path
             and _member(f["owner"],site) and _member(site,f["argument"]) and site["line"] == side["line"]
             and site["byteOffset"] == side["byteOffset"] == side["matchByteOffset"]
             and type(f["sourceSteps"]) is int and 0 < f["sourceSteps"] <= 2048
             and type(steps) is list and 0 < len(steps) <= LIMIT
             and type(f["calls"]) is list and len(f["calls"]) <= 64)
        for pair in f["calls"]:
            need(_clear(pair) and all(_site(pair[k]) and pair[k]["file"] == path for k in ("site","target")))
        used = set()
        for i, step in enumerate(steps):
            need(_clear(step) and _site(step["site"]) and step["site"]["file"] == path)
            refs, op = step["sources"], step["op"]
            need(type(refs) is list and len(refs) == OPS[op]
                 and all(type(r) is int and 0 <= r < i for r in refs))
            _verified_band(step, [steps[r]["type"] for r in refs])
            need(event not in event_mask(steps, i))
            used.update(refs)
        need(used == set(range(len(steps) - 1)) and
             digest({k:v for k,v in f.items() if k != "evidenceTag"}) == f["evidenceTag"])
        return None, ("integer-event", ABI, index, event)
    except (Unsupported, ValueError, TypeError, KeyError, IndexError, RecursionError):
        return "unverified", None
