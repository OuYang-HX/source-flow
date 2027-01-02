"""Replay the closed object graph before deferring a hand-off in a review."""
from .object_sharing import _ASSUMPTIONS, _LANGS, assumptions as required_notes
from .review_inputs import _site
from .review_queue import _clear


def _point(site, path):
    return _clear(site) and _site(dict(file=path, line=site.get("line"), byteOffset=site.get("byteOffset")))


def _inside(small, large):
    a, b = small["byteOffset"], large["byteOffset"]
    return small["line"] >= large["line"] and b["start"] < a["start"] and a["end"] <= b["end"]


def _closed(graph, roots, outer, path):
    if type(graph) is not list or not 2 <= len(graph) <= 64:
        return False

    def valid(i):
        return type(i) is int and 0 <= i < len(graph)

    if type(roots) is not list or len(roots) != 2 or not all(map(valid, roots)):
        return False
    size, positions = 0, set()
    for node in graph:
        if not _point(node, path) or not _inside(node, outer):
            return False
        positions.add(node["byteOffset"]["start"])
        slots, edges = node.get("slots"), node.get("children")
        if type(slots) is not list or type(edges) is not list or len(slots) > 64 or len(edges) > 64:
            return False
        size += len(slots)
        if (size > 128 or not all(n is None or valid(n) for n in slots) or not all(map(valid, edges))
                or edges != sorted({n for n in slots if n is not None})):
            return False
    if len(positions) != len(graph):
        return False
    seen = set()
    for root in roots:
        group = set()
        stack = [root]
        while stack:
            item = stack.pop()
            if item in seen:
                return False
            if item not in group:
                group.add(item)
                stack.extend(graph[item]["children"])
        seen.update(group)
    return len(seen) == len(graph)


def check(f, side, path, *, inputs=None):
    if "branches" in f:
        from . import storage_branches
        return storage_branches.check(f,side,path,check)
    if f.get("comparison") == "present":
        return "match", None
    lang = side["language"]
    native = lang in ("c","cpp")
    fixed = lang=="rust" or lang=="go" and "storageTrace" in f
    if fixed:
        from .fixed_sharing import ASSUMPTIONS as assumptions, verified as fixed_verified
    elif native:
        from .native_sharing import ASSUMPTIONS as assumptions, verified
    else:
        assumptions = _ASSUMPTIONS
    paired = "originArgument" in f
    helper = any(k in f for k in ("helpers", "helperTrace", "calls"))
    required = required_notes(assumptions, paired)
    if helper:
        from .sharing_program import notes, verified as replay_helpers
        if native or fixed or f.get("helpers") not in ("locals", "snapshot"):
            return "unverified", None
        required = notes(f["helpers"], paired, "records" in f)
    if (f.get("comparison") != "absent" or f.get("relation") != "separate" or f.get("shared") != []
            or f["assumptions"] != required or not (native or fixed or lang in _LANGS)
            or (native or fixed) != ("storageTrace" in f) or fixed != ("delivery" in f)):
        return "unverified", None
    selection, argument = f.get("selection"), f.get("argument")
    if (selection not in ("argument", "return") or selection == "return" and "argument" in f
            or selection == "argument" and (type(argument) is not int or not 0 <= argument < 8)):
        return "unverified", None
    site, scope, origin, value = (f.get(k) for k in ("site", "scope", "origin", "value"))
    if (not all(_point(p, path) for p in (site, scope, origin, value))
            or site["byteOffset"] != side.get("byteOffset") or not _inside(site, scope)
            or not _inside(value, site) or not _inside(origin, scope)
            or not helper and not _closed(f.get("objects"), f.get("roots"), scope, path)):
        return "unverified", None
    if paired:
        source,arity = f["originArgument"],f.get("argumentCount")
        if (selection!="argument" or type(source) is not int or type(arity) is not int
                or not 0<=source<arity<=8 or argument>=arity or source==argument or not _inside(origin,site)):
            return "unverified",None
        a,b = (origin,value) if source<argument else (value,origin)
        if a["byteOffset"]["end"]>=b["byteOffset"]["start"]:
            return "unverified",None
    elif "argumentCount" in f or origin["byteOffset"]["end"]>site["byteOffset"]["start"]:
        return "unverified",None
    if native and not verified(f) or fixed and not fixed_verified(f,lang):
        return "unverified", None
    if helper:
        if (type(f.get("helperTrace")) is not dict or f["helperTrace"].get("inputs") != inputs
                or not replay_helpers(f, lang, path)):
            return "unverified", None
        return None, (selection, argument, f.get("originArgument"), f["helpers"])
    return None, (selection, argument, f.get("originArgument"))
