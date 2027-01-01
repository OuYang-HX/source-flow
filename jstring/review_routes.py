"""Defer only a fully answered negative invocation-relationship question."""
from .review_inputs import _site
from .review_questions import select_question
from .review_queue import _clear


def _check(fact, side, path):
    if fact.get("comparison") == "present":
        return "route", None
    if fact.get("comparison") != "absent":
        return "unknown", None
    model = fact.get("model")
    if model in ("entry-use","entry-declaration"):
        from .entry_use import verify
        return verify(fact,side,path)
    if model=="exception-escape":
        from .exception_call_review import verify
        return verify(fact,side,path)
    if model in ("callback-overlap","callback-schedule","callback-interrupt"):
        from .callback_overlap_review import verify
        return verify(fact,side,path)
    if model in ("shared-callback", "callback-operation"):
        from .callback_review import verify
        return verify(fact, side, path)
    routes = fact.get("evidence")
    roles = ("entry", "other") if model == "shared-target" else ("entry",)
    search = fact.get("search")
    if (model not in ("entry", "reentry", "shared-target") or type(routes) is not list
            or len(routes) != len(roles) or not _site(fact.get("target")) or not _clear(search)
            or any(type(search.get(k)) is not int or search[k] < 0 for k in ("sites", "candidates", "names"))
            or search["names"] == 0 or type(fact.get("visited")) is not int or fact["visited"] <= 0
            or not _site(dict(file=path, line=side.get("line"), byteOffset=side.get("byteOffset")))):
        return "unverified", None
    missing, entries = False, []
    for route, role in zip(routes, roles, strict=True):
        if (not _clear(route) or route.get("role") != role or not _site(route.get("declaration"))
                or type(route.get("calls")) is not list or len(route["calls"]) > 8
                or route.get("found") is not bool(route["calls"]) or not all(map(_site, route["calls"]))):
            return "unverified", None
        if not route["found"]:
            missing = True
        elif role == "entry":
            selected = route["calls"][-1]
            if selected["file"] != path or selected["byteOffset"] != side["byteOffset"]:
                return "unverified", None
        entries.append(route["declaration"]["file"])
    if not missing:
        return "unverified", None
    if "receiver" in fact or "receiverSite" in fact or side.get("language")=="java":
        from .current_instance import valid
        if not valid(fact,side,path):
            return "unverified",None
    return None, (model, entries)


def select_routes(report):
    return select_question(report, "call_contexts", "call-contexts", _check)


def brief(fact):
    """Keep at most three positions per witness, with explicit omission."""
    from .git_snapshot import validate_path
    if fact.get("model") in ("entry-use","entry-declaration"):
        from .entry_use import brief as summarize
        return summarize(fact)
    if fact.get("model")=="exception-escape":
        from .exception_calls import brief as explain
        return explain(fact)
    if fact.get("model") in ("callback-overlap","callback-schedule","callback-interrupt"):
        from .callback_overlap_review import brief as explain
        return explain(fact)
    if fact.get("model") in ("shared-callback", "callback-operation"):
        from .callback_review import brief as compact
        return compact(fact)
    routes = []
    for row in fact["evidence"]:
        calls = row["calls"]
        sites = []
        for point in calls[:3]:
            if not _site(point):
                raise ValueError("invalid context call position")
            file = validate_path(point["file"])
            if len(file.encode()) <= 256:
                span = point["byteOffset"]
                sites.append(dict(file=file, line=point["line"], start=span["start"], end=span["end"]))
        routes.append(dict(role=row["role"], found=row["found"], calls=len(calls), sites=sites,
                           omittedCalls=len(calls) - len(sites)))
    return routes
