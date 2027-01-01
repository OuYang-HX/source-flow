"""Bounded zero/nonzero partitions through ordinary returns and fallthrough."""
from . import conditional_handles as branches
from .handle_protocol import _bounded


def walk(initial,formals):
    _bounded(len(formals)<=branches._MAX_FORMALS,"path parameter limit exceeded")
    params = tuple(p.text for p in formals)
    initial.inputs = list(range(1<<len(params)))
    initial.tests = []
    initial.budget = [8192]
    finished = []
    fell = branches._walk([initial],initial.rows,params,0,exits=finished)
    finished.extend((path,None) for path in fell)
    return sorted(finished,key=lambda pair:pair[0].inputs[0])


def checked(f,side,path,assumptions,*,detached=False,structured=False):
    """Verify the whole decision tree, returning the last parameter end on success."""
    from .review_inputs import _site, _member
    from .review_observations import _point
    from .review_queue import _clear
    bad = None
    params,paths = f.get("parameters"),f.get("paths")
    site,owner = f.get("site"),f.get("owner")
    scope = f.get("scope") if detached else owner
    if (not _point(side,path) or side.get("matchByteOffset")!=side["byteOffset"]
            or not _site(owner) or owner["file"]!=path or not _member(owner,site)
            or site["byteOffset"]!=side["byteOffset"] or site["line"]!=side["line"]
            or not _site(scope) or scope["file"]!=path
            or f["assumptions"]!=assumptions or f.get("branches")!="zero-tests"
            or type(f.get("policyTag")) is not str or len(f["policyTag"])!=64
            or type(params) is not list or len(params)>branches._MAX_FORMALS
            or type(f.get("inputs")) is not int or f["inputs"]!=1<<len(params)
            or type(paths) is not list or not 1<=len(paths)<=f["inputs"]
            or f.get("matching")!=[]):
        return bad
    owner = scope
    start = owner["byteOffset"]["end"] if detached else site["byteOffset"]["start"]
    prev = owner["byteOffset"]["start"]
    for p in params:
        if not _point(p,path) or not prev<p["byteOffset"]["start"]<p["byteOffset"]["end"]<start:
            return bad
        prev = p["byteOffset"]["end"]
    seen,forks = set(),{}
    events = points = 0
    for part in paths:
        if (not _clear(part) or type(part.get("tests")) is not list or len(part["tests"])>branches._MAX_TESTS
                or type(part.get("events")) is not list or len(part["events"])>96 or "exit" not in part):
            return bad
        allowed = list(range(f["inputs"]))
        end,decisions = prev,()
        for test in part["tests"]:
            if (not _clear(test) or not _point(test.get("site"),path)
                    or type(test.get("parameter")) is not int or not 0<=test["parameter"]<len(params)
                    or type(test.get("equal")) is not bool or type(test.get("taken")) is not bool
                    or not end<test["site"]["byteOffset"]["start"]<owner["byteOffset"]["end"]):
                return bad
            span = test["site"]["byteOffset"]
            end = span["start"]
            guard = end,span["end"],test["parameter"],test["equal"]
            if span["end"]>owner["byteOffset"]["end"] or forks.setdefault(decisions,guard)!=guard:
                return bad
            decisions += (test["taken"],)
            yes,no = branches._partition(allowed,len(params),test["parameter"],test["equal"])
            allowed = yes if test["taken"] else no
        if (forks.setdefault(decisions,None) is not None or not allowed or part.get("rows")!=allowed
                or not all(type(i) is int for i in part["rows"]) or not seen.isdisjoint(allowed)):
            return bad
        seen.update(allowed)
        stop = part["exit"]
        if stop is not None and (not _point(stop,path)
                or not (prev if structured else end)<stop["byteOffset"]["start"]<stop["byteOffset"]["end"]<=owner["byteOffset"]["end"]):
            return bad
        events += len(part["events"])
        for e in part["events"]:
            if not _clear(e) or type(e.get("sites")) is not list:
                return bad
            points += len(e["sites"])
        if events>branches._MAX_EVENTS or points>branches._MAX_SITES:
            return bad
    return prev if len(seen)==f["inputs"] else None
