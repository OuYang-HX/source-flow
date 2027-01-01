"""Explicit Java monitor questions at one assignment, with lexical evidence."""
from .decision_errors import Exhausted, Unsupported
from .member_paths import need
from .member_policy import _inside
from .monitor_java import MAX_DEPTH, extract
from .serial_fields import _Unknown

MODELS = ("shared", "monitor", "common", "singleton", "double")
_CHECKS = {"singleton": 1, "double": 2}


def unknown(reason):
    return dict(kind="monitor-scope", status="unsupported", comparison="unknown", complete=False,
                assumptions=[], reasons=[reason])


def _assumptions(model):
    return ["well-formed Java with ordinary bindings and normal completion",
            "only direct writes in the supplied class, no external effects",
            {"shared": "the assigned role requires the declaring class monitor",
             "monitor": "the assigned role disallows monitor use around the write",
             "common": "the two writers require a common stable monitor across arbitrary receivers",
             "singleton": "the assigned role requires a class monitor before the first null check",
             "double": "two null checks with a class-guarded inner check, ordinary Java volatile semantics"}[model]]


def _keys(locks):
    keys = set()
    for lock in locks:
        if lock["kind"] == "class":
            keys.add("class")
        if lock["kind"] == "field":
            keys.add(lock["declaration"]["byteOffset"]["start"])
    return keys


def _match(f):
    model, locks, tests = f["model"], f["locks"], f["checks"]
    need(len(tests) == _CHECKS.get(model, 0), "unexpected number of enclosing null checks")
    if model == "monitor":
        return bool(locks)
    if model == "shared":
        return "class" not in _keys(locks)
    if model == "common":
        return not (_keys(locks) & _keys(f["peer"]["locks"]))
    if model == "double":
        need("class" in _keys(locks[:tests[1]["depth"]]), "inner check outside class monitor")
        if f["volatile"]:
            return False
    return "class" not in _keys(locks[:tests[0]["depth"]])


def describe(node, lang, *, model):
    try:
        need(lang == "java", "expected Java")
        details = extract(node, model in _CHECKS, model == "common")
        fact = dict(kind="monitor-scope", status="solved", model=model, complete=True,
                    reasons=[], assumptions=_assumptions(model), **details)
        fact["comparison"] = "present" if _match(fact) else "absent"
        return fact
    except _Unknown as exc:
        return unknown(str(exc))
    except (Unsupported, Exhausted) as exc:
        return dict(unknown(str(exc)), status=exc.reason.value)


def _before(left, right):
    return left["byteOffset"]["end"] <= right["byteOffset"]["start"] and left["line"] <= right["line"]


def _separate(a, b):
    return _before(a, b) or _before(b, a)


def _verify(row, owner, field, declarations):
    from .review_queue import _clear
    need(_clear(row) and type(row.get("static")) is bool)
    method, site = row.get("method"), row.get("site")
    _inside(method, owner)
    _inside(site, method)
    need(_separate(method, field))
    locks, tests = row.get("locks"), row.get("checks")
    need(type(locks) is list and len(locks) <= MAX_DEPTH+1 and type(tests) is list and len(tests) <= 2)
    outer = method
    for i, lock in enumerate(locks):
        need(_clear(lock) and lock.get("kind") in ("class", "instance", "field"))
        loc = lock.get("site")
        if i == 0 and loc == method:
            need(lock["kind"] == ("class" if row["static"] else "instance"))
        else:
            _inside(loc, outer)
            need(not row["static"] or lock["kind"] != "instance")
        _inside(site, loc)
        outer = loc
        if lock["kind"] == "field":
            decl = lock.get("declaration")
            _inside(decl, owner)
            need(_separate(decl, field) and all(decl == d or _separate(decl, d) for d in declarations))
            declarations.append(decl)
        else:
            need("declaration" not in lock)
    last = None
    for test in tests:
        need(_clear(test) and type(test.get("depth")) is int and 0 <= test["depth"] <= len(locks))
        loc = test.get("site")
        _inside(loc, method)
        need(_before(loc, site) and (last is None or _before(last, loc)))
        for i, lock in enumerate(locks):
            if i < test["depth"]:
                _inside(loc, lock["site"])
            else:
                need(_before(loc, lock["site"]))
        last = loc


def check(f, side, path):
    """Only a coherent negative with replayed lock identity can leave this queue."""
    if f.get("comparison") == "present":
        return "match", None
    try:
        from .review_queue import _clear
        model, owner, field = f.get("model"), f.get("owner"), f.get("field")
        need(side.get("language") == "java" and model in MODELS and f.get("comparison") == "absent"
             and f.get("assumptions") == _assumptions(model) and type(f.get("volatile")) is bool
             and (model in _CHECKS or not f["volatile"]))
        _inside(owner, None)
        _inside(field, owner)
        declarations = []
        _verify(f, owner, field, declarations)
        methods = [f["method"]]
        need(_clear(side.get("byteOffset")) and side["byteOffset"] == f["site"]["byteOffset"])
        if model == "common":
            peer = f.get("peer")
            _verify(peer, owner, field, declarations)
            need(peer["checks"] == [] and _separate(peer["method"], f["method"]))
            methods.append(peer["method"])
        else:
            need("peer" not in f)
        need(all(_separate(m, d) for m in methods for d in declarations) and not _match(f))
    except Unsupported:
        return "unverified", None
    return None, model
