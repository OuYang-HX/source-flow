"""Discharge one selected acquisition on the ordinary exits that actually reach it."""
from . import conditional_handles as branches, handle_syntax
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, parameters
from .event_order import _Unknown
from .guarded_events import _check
from .handle_protocol import _bounded
from .model import children
from .shape_schema import digest
from .structure import SyntaxIndexExhausted, enclosing, position

_ASSUMPTIONS = [branches.ASSUMPTION,
                "supplied direct operation names have only their declared effects and return normally",
                "fresh identities, copies preserve identity, no implicit release or outside aliases",
                "only the selected identity must be released at least once before every reached normal exit"]


def bare_return(stmt,lang):
    node = stmt
    if lang=="rust" and stmt.type=="expression_statement":
        parts = children(stmt)
        if len(parts)==1:
            node = parts[0]
    if node.type!=("return_expression" if lang=="rust" else "return_statement"):
        return False
    _check(not children(node),"returning a value can transfer ownership")
    return True


def _exits(callers,file,lang,owner,options):
    initial = branches._Path(callers,file,lang,owner,options)
    formals = parameters(owner,lang)
    _bounded(len(formals)<=branches._MAX_FORMALS,"exit parameter limit exceeded")
    params = tuple(p.text for p in formals)
    initial.inputs = list(range(1<<len(params)))
    initial.tests = []
    initial.budget = [8192]
    finished = []
    fell = branches._walk([initial],initial.rows,params,0,exits=finished)
    finished.extend((path,None) for path in fell)
    paths = []
    sites = events = 0
    for path,stmt in sorted(finished,key=lambda pair:pair[0].inputs[0]):
        sites += path.sites
        events += len(path.events)
        _bounded(events<=branches._MAX_EVENTS and sites<=branches._MAX_SITES,"exit evidence limit exceeded")
        paths.append(dict(rows=path.inputs,tests=path.tests,exit=position(stmt) if stmt else None,
                          events=path.events,handles=path.states))
    return [position(p) for p in formals],paths,len(initial.summaries)


def _tracked(events,span):
    return next((e["handle"] for e in events if e["role"]=="acquire"
                 and e["sites"][0]["byteOffset"]==span),None)


def _project(paths,span):
    reached,matching,results = [],[],[]
    for path in paths:
        idx = _tracked(path["events"],span)
        if idx is not None:
            reached.extend(path["rows"])
            if path["handles"][idx]!="released":
                matching.extend(path["rows"])
        results.append(dict(path,selectedHandle=idx))
    _check(reached,"the selected call has no executed acquisition")
    return dict(paths=results,reached=sorted(reached),matching=sorted(matching),
                comparison="present" if matching else "absent")


def describe(callers,file,node,lang,*,contract,_plans=None):
    reply = dict(kind="handle-state",model="release-exit",branches="zero-tests",status="unsupported",
                 comparison="unknown",complete=False,reasons=[],handles=[],events=[],
                 assumptions=list(_ASSUMPTIONS))
    try:
        _,key = handle_syntax.callee(node)
        _check(key.decode("ascii")==contract["acquire"],"select the acquisition call")
        owner = enclosing(node)
        _check(owner is not None,"expected a procedure")
        tag = digest(contract)
        cache = "ordinary-exits",file,owner,tag
        saved = _plans.get(cache) if _plans is not None else None
        if saved is None:
            saved = _exits(callers,file,lang,owner,contract)
            if _plans is not None:
                if len(_plans)>=4:
                    _plans.pop(next(iter(_plans)))
                _plans[cache] = saved
        params,paths,n = saved
        site = _at(file,node)
        projection = _project(paths,site["byteOffset"])
        reply.update(projection,policyTag=tag,site=site,owner=_at(file,owner),summaries=n,
                     inputs=1<<len(params),parameters=params,status="solved",complete=True)
        reply["evidenceTag"] = digest(reply)
    except (Exhausted,IndexLimit,SyntaxIndexExhausted,RecursionError) as exc:
        reply.update(status="exhausted",reasons=[str(exc) or "exit work limit exceeded"])
    except (_Unknown,Unsupported,Unresolved) as exc:
        reply.update(reasons=[str(exc) or "unverified exit"])
    return reply


def brief(f):
    out = dict(inputs=f["inputs"],paths=len(f["paths"]),reached=len(f["reached"]),
               matching=len(f["matching"]),summaries=f["summaries"])
    if f["matching"]:
        i = f["matching"][0]
        path = next(p for p in f["paths"] if i in p["rows"])
        exit_point = path["exit"]
        j = path["selectedHandle"]
        out["example"] = dict(row=i,state=path["handles"][j],
                              exitLine=exit_point["line"] if exit_point else None)
    return out


def _verify(f,side,path):
    from .review_inputs import _site, _member
    from .review_observations import _point, _replay
    from .review_queue import _clear
    bad = "unverified",None
    params,paths = f.get("parameters"),f.get("paths")
    site,owner = f.get("site"),f.get("owner")
    if (not _point(side,path) or side.get("matchByteOffset")!=side["byteOffset"]
            or not _site(owner) or owner["file"]!=path or not _member(owner,site)
            or site["byteOffset"]!=side["byteOffset"] or site["line"]!=side["line"]
            or f["assumptions"]!=_ASSUMPTIONS or f.get("branches")!="zero-tests"
            or type(f.get("policyTag")) is not str or len(f["policyTag"])!=64
            or type(f.get("summaries")) is not int or not 0<=f["summaries"]<=16
            or type(params) is not list or len(params)>branches._MAX_FORMALS
            or type(f.get("inputs")) is not int or f["inputs"]!=1<<len(params)
            or type(paths) is not list or not 1<=len(paths)<=f["inputs"]
            or f.get("events")!=[] or f.get("handles")!=[] or f.get("matching")!=[]):
        return bad
    prev = owner["byteOffset"]["start"]
    for p in params:
        if not _point(p,path) or not prev<p["byteOffset"]["start"]<p["byteOffset"]["end"]<site["byteOffset"]["start"]:
            return bad
        prev = p["byteOffset"]["end"]
    seen,active,forks = set(),[],{}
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
                or not end<stop["byteOffset"]["start"]<stop["byteOffset"]["end"]<=owner["byteOffset"]["end"]):
            return bad
        states = _replay(part["events"],path,"release-exit",False)
        if states is None or states!=part.get("handles"):
            return bad
        limit = (stop or owner)["byteOffset"]["start" if stop else "end"]
        for e in part["events"]:
            # Helper sites may lie outside the owner. The outer call and
            # both sides of a local binding must precede this path's exit.
            for point in (e["sites"] if e["role"]=="bind" else e["sites"][:1]):
                at = point["byteOffset"]
                if not prev<at["start"]<at["end"]<=limit:
                    return bad
        events += len(part["events"])
        points += sum(len(e["sites"]) for e in part["events"])
        if events>branches._MAX_EVENTS or points>branches._MAX_SITES:
            return bad
        idx = _tracked(part["events"],site["byteOffset"])
        if ("selectedHandle" not in part or type(part["selectedHandle"]) is not type(idx)
                or part["selectedHandle"]!=idx):
            return bad
        if idx is not None:
            if states[idx]!="released" or stop and site["byteOffset"]["end"]>stop["byteOffset"]["start"]:
                return bad
            active.extend(allowed)
    if (len(seen)!=f["inputs"] or not active or sorted(active)!=f.get("reached")
            or not all(type(i) is int for i in f["reached"])
            or f.get("evidenceTag")!=digest({k:v for k,v in f.items() if k!="evidenceTag"})):
        return bad
    return None,("release-exit",f["policyTag"])


def verify(f,side,path):
    try:
        return _verify(f,side,path)
    except (KeyError,TypeError,ValueError,RecursionError):
        return "unverified",None
