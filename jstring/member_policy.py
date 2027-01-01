"""One declaration, explicit field role and an optional bounded, direct member graph."""
from .decision_errors import Exhausted, Unsupported
from .member_java import MARKERS as _MARKERS
from .member_paths import MAX_METHODS, MAX_POINTS, bound, need, route
from .structure import position

MODELS = ("package", "open", "variable", "inner", "copy", "persist", "publicUse")


def unknown(reason):
    return dict(kind="member-policy", status="unsupported", comparison="unknown", complete=False,
                assumptions=[], reasons=[reason], route=[])


def _assumptions(lang, model):
    assumptions = ["well-formed source with ordinary bindings and no external rewriting",
                   "the selected field is assigned its role by the caller"]
    if lang == "cpp":
        assumptions.append("C++17 or later, no macro substitution, const denotes a read-only declaration")
    if model == "publicUse":
        assumptions.append("only direct calls within this class and ordinary execution, no overriding")
    elif model in ("copy", "persist"):
        assumptions.append("only a directly spelled standard marker and field eligibility")
    return assumptions


def _match(f):
    access = f["access"]
    return {"package": access == "package", "open": access == "public",
            "variable": access == "public" and not f["final"], "inner": f["nested"] == "inner",
            "copy": _MARKERS[0] in f["markers"] and not f["static"],
            "persist": _MARKERS[1] in f["markers"] and not (f["static"] or f["transient"]),
            "publicUse": bool(f["route"])}[f["model"]]


def _totals(rows):
    return [len(rows)] + [sum(len(row[k]) for row in rows) for k in ("calls", "uses")]


def describe(node, lang, *, model):
    try:
        need(node.type == "field_declaration" and lang in ("java", "cpp"), "expected a single field declaration")
        bound(node.parent.descendant_count <= 4096 and node.parent.end_byte-node.parent.start_byte <= 65536)
        if lang == "java":
            from .member_java import extract
            from .serial_fields import _Unknown
            try:
                details = extract(node, model)
            except _Unknown as exc:
                raise Unsupported(str(exc)) from exc
        else:
            from .member_cpp import extract
            details = extract(node, model)
        methods = details["methods"]
        path = route(methods)
        fact = dict(kind="member-policy", status="solved", site=position(node), model=model, complete=True,
                    assumptions=_assumptions(lang, model), reasons=[], totals=_totals(methods),
                    hops=len(path), route=path, **details)
        fact["comparison"] = "present" if _match(fact) else "absent"
        return fact
    except (Unsupported, Exhausted) as exc:
        return dict(unknown(str(exc)), status=exc.reason.value)


def _inside(site, container):
    from .review_queue import _clear
    need(_clear(site) and type(site.get("line")) is int and site["line"] > 0)
    span = site.get("byteOffset")
    need(_clear(span) and type(span.get("start")) is int and type(span.get("end")) is int
         and 0 <= span["start"] < span["end"])
    if container:
        outer = container["byteOffset"]
        need(outer["start"] < span["start"] and span["end"] < outer["end"]
             and site["line"] >= container["line"])


def _verify(rows, totals, owner, site):
    from .review_queue import _clear
    need(type(rows) is list and len(rows) <= MAX_METHODS and type(totals) is list
         and len(totals) == 3 and all(type(n) is int for n in totals))
    count, last = 0, -1
    for row in rows:
        need(_clear(row) and row.get("access") in ("public", "private", "protected", "package"))
        method = row.get("method")
        _inside(method, owner)
        span, selected = method["byteOffset"], site["byteOffset"]
        need(span["start"] >= last and (span["end"] <= selected["start"] or selected["end"] <= span["start"]))
        last = span["end"]
        calls, uses = row.get("calls"), row.get("uses")
        need(type(calls) is list and type(uses) is list)
        count += len(calls) + len(uses)
        need(count <= MAX_POINTS)
        for edge in calls:
            need(_clear(edge) and type(edge.get("target")) is int and 0 <= edge["target"] < len(rows))
            _inside(edge.get("site"), method)
        for use in uses:
            _inside(use, method)
    need(totals == _totals(rows))


def check(f, side, path):
    """Only defer negatives with compatible roles and replayable declaration or path evidence."""
    if f.get("comparison") == "present":
        return "match", None
    try:
        from .review_queue import _clear
        model, lang = f.get("model"), side["language"]
        need(lang in ("java", "cpp") and model in MODELS and f.get("comparison") == "absent"
             and f["assumptions"] == _assumptions(lang, model))
        owner, site = f.get("owner"), f.get("site")
        _inside(owner, None)
        _inside(site, owner)
        need(site["byteOffset"] == side.get("byteOffset") and _clear(side["byteOffset"]))
        need(f.get("nested") in ("top", "inner", "static")
             and f.get("access") in ("public", "private", "protected", "package")
             and all(type(f.get(k)) is bool for k in ("static", "final", "transient")))
        markers = f.get("markers")
        need(type(markers) is list and len(markers) <= 2 and markers == [m for m in _MARKERS if m in markers])
        if lang == "cpp":
            need(model in ("open", "variable", "publicUse") and not markers and not f["static"]
                 and not f["transient"] and f["access"] != "package" and f["nested"] == "top")
        rows = f.get("methods")
        if model == "publicUse":
            need(f["access"] == "private" and not f["static"] and f["nested"] == "top" and not markers)
        else:
            need(rows == [] and (model not in ("copy", "persist") or f["nested"] == "top"))
        _verify(rows, f.get("totals"), owner, site)
        need(type(f.get("hops")) is int and f["hops"] == 0 and f.get("route") == route(rows) == []
             and not _match(f))
    except Unsupported:
        return "unverified", None
    return None, model
