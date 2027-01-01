"""Separate resolved auxiliary markers from use and release observations."""
from . import handle_disposition as disposition, handle_syntax as syntax
from .guarded_events import _check
from .handle_typestate import _table, machine
from .structure import enclosing, position


_NOTE = "a single direct same-file marker declaration fixes the role, no state verdict at this call"


def _auxiliary(model):
    if model == "typestate":
        return ("acquire", "otherAcquire", "release")
    roles = ("acquire", "release", "use", *disposition.EXTRA.get(model, ()))
    return tuple(r for r in roles if not disposition.terminal(model, r))


def classify(callers, file, lang, node, contract, name, plans):
    """No fallback to spelling for indirect, ambiguous or shape-incompatible calls."""
    model = contract["model"]
    role = next((k for k in _auxiliary(model) if contract.get(k)==name), None)
    transitions = contract.get("transitions", {})
    _check(role or name in transitions, "expected a direct observation marker")
    _, actual = syntax.call(node, lang)
    _check(len(actual) == 1, "expected one marker argument")
    owner = enclosing(node)
    key = ("marker declarations", file, owner)
    entry = plans.get(key) if plans is not None else None
    if entry is None:
        entry = syntax.module(callers.ev, file, lang, owner), set()
        if plans is not None:
            if len(plans) >= 4:
                plans.pop(next(iter(plans)))
            plans[key] = entry
    declarations, checked = entry
    decl = declarations.get(name)
    _check(decl and decl != owner, "expected an independent marker declaration")
    target = callers.resolver.resolve(file, node)
    _check(target.file == file and target.unit == decl and tuple(actual)==tuple(target.arguments)
           and len(target.params) == 1, "inconsistent marker resolution")
    effect = "acquire" if role in ("acquire", "otherAcquire") else "statement"
    if (decl, effect) not in checked:
        syntax.marker(decl, lang, effect)
        checked.add((decl, effect))
    marker = dict(role=role or "transition", call=position(node), declaration=position(decl),
                  actual=position(actual[0]), formal=position(target.params[0]))
    if not role:
        marker["operation"] = tuple(transitions).index(name)
    output = dict(status="solved", comparison="support", complete=True,
                  assumptions=[_NOTE], marker=marker)
    if model == "typestate":
        output["machine"] = machine(contract)
    return output


def _inside(whole, part):
    outer, inner = whole["byteOffset"], part["byteOffset"]
    return outer["start"] < inner["start"] < inner["end"] < outer["end"]


def _check_role(f, side, path):
    from .review_observations import _handle, _point
    from .review_queue import _clear

    bad = "unverified", None
    model = f.get("model")
    if model not in disposition.MODELS:
        return bad
    if f.get("comparison") != "support":
        if "marker" in f or _NOTE in f["assumptions"]:
            return bad
        return _handle(f, side, path)
    proof, spec = f.get("marker"), f.get("machine")
    if (not _clear(proof) or f.get("assumptions") != [_NOTE] or f.get("events") != []
            or f.get("handles") != [] or "paths" in f or "selectedHandle" in f
            or not _point(side, path) or side.get("matchByteOffset") != side["byteOffset"]
            or not all(_point(proof.get(k), path) for k in ("call", "actual", "declaration", "formal"))):
        return bad
    role, op = proof.get("role"), proof.get("operation")
    if model == "typestate":
        if (type(spec) is not dict or spec.keys() != {"second","allowed","transitions"}
                or not _table(spec["transitions"], spec["second"], spec["allowed"])
                or role == "otherAcquire" and not spec["second"]
                or role == "transition" and (type(op) is not int or not 0 <= op < len(spec["transitions"]))):
            return bad
    elif "machine" in f or role == "transition":
        return bad
    if (role != "transition" and role not in _auxiliary(model)
            or (role == "transition") != ("operation" in proof)
            or proof["call"]["byteOffset"] != side["byteOffset"] or proof["call"]["line"] != side["line"]
            or not _inside(proof["call"],proof["actual"])
            or not _inside(proof["declaration"],proof["formal"])):
        return bad
    call, decl = (proof[k]["byteOffset"] for k in ("call","declaration"))
    if not (call["end"] <= decl["start"] or decl["end"] <= call["start"]):
        return bad
    return None, ("support", model, role, op, spec)


def select_markers(report):
    from .review_questions import select_question

    rows, counts = select_question(report, "handle_state", "handle-observations", _check_role)
    retained = {id(r) for r in rows}
    support = sum(r["after"]["facts"]["handle_state"]["comparison"] == "support"
                  for r in report["items"] if r.get("needsReview") is True and id(r) not in retained)
    counts.update(supporting=support, answered=counts["deferred"]-support)
    return rows, counts
