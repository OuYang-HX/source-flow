"""Enumerate bounded incoming paths to one selected integer observation."""
from . import handle_syntax
from .argument_sources import _CALL
from .model import children
from .range_program import Machine, limit, need, summarize
from .range_syntax import Lower
from .structure import function_name, position


def _incoming(table,lang):
    incoming = {fn:[] for fn in table.values()}
    ambiguous = set()
    names = {name.encode():fn for name,fn in table.items()}
    for owner in table.values():
        pending = [owner.child_by_field_name("body")]
        while pending:
            node = pending.pop()
            if node.type in ("identifier","field_identifier","property_identifier"):
                need(node.text.isascii() and b"\\" not in node.text,"unconfirmed name spelling")
                if node.text in names:
                    target = names[node.text]
                    parent = node.parent
                    if parent.type not in _CALL or node not in (
                            parent.child_by_field_name("function"),parent.child_by_field_name("name")):
                        ambiguous.add(target)
                    else:
                        incoming[target].append((owner,parent))
            pending.extend(reversed(children(node)))
    return incoming,ambiguous


def _paths(owner,lang,table):
    incoming,ambiguous = _incoming(table,lang)
    paths = []

    def visit(target,stack,tail):
        need(target not in stack and target not in ambiguous,"recursive or indirect caller")
        limit(len(tail)<=6)
        if not incoming[target]:
            need(tail,"no incoming local call in this snapshot")
            paths.append(tail)
            limit(len(paths)<=8)
            return
        for caller,site in incoming[target]:
            name,_ = handle_syntax.call(site,lang)
            need(name.decode()==function_name(target,lang),"ambiguous call binding")
            visit(caller,(*stack,target),[(caller,site),*tail])

    visit(owner,(),[])
    return paths


def lower_routes(owner,lang,table,shared,arity,*,root_arity=None):
    routes = []
    reverse = shared.reverse
    paths = reverse.paths(owner) if reverse else _paths(owner,lang,table)
    for path in paths:
        route = []
        expected = arity
        target = owner
        for index in reversed(range(len(path))):
            caller,call = path[index]
            lower = Lower(caller,lang,call,expansion=shared,inner=index>0 or root_arity is not None,
                          callee=target if reverse else None)
            if index==0 and root_arity is not None:
                need(lower.arity==root_arity,"entry parameters differ from the declared domains")
            edge = reverse.edge(caller,target) if reverse else {}
            args = (reverse.resolve(caller,call,{})[2] if reverse else handle_syntax.call(call,lang)[1])
            need(len(args)==expected,"incoming call arity mismatch")
            route.append(dict(owner=position(caller),parameters=lower.formals,at=position(call),
                              expected=expected,program=lower.program(),**edge))
            expected,target = lower.arity,caller
        routes.append(list(reversed(route)))
    return routes


def _inside(owner,point):
    outer,inner = owner["byteOffset"],point["byteOffset"]
    return outer["start"]<inner["start"]<inner["end"]<=outer["end"]


def _frame(frame,site,path,*,allow_empty=False):
    from .review_observations import _point
    owner,params = frame["owner"],frame["parameters"]
    need(_point(owner,path) and type(params) is list and int(not allow_empty)<=len(params)<=8)
    need(_point(site,path) and _inside(owner,site))
    last = owner["byteOffset"]["start"]
    for point in params:
        need(_point(point,path) and _inside(owner,point) and last<point["byteOffset"]["start"])
        last = point["byteOffset"]["end"]
    need(last<=site["byteOffset"]["start"])
    return len(params)


def inspect(evidence,path,policy,site,verify):
    """Check each incoming frame including prefixes which reach no input."""
    routes = evidence["routes"]
    need(type(routes) is list and 1<=len(routes)<=8)
    arity = _frame(evidence,site,path)
    calls,seen = [],set()
    for route in routes:
        need(type(route) is list and 1<=len(route)<=6)
        occupied = [(path,evidence["owner"])]
        expected = arity
        destination,name = path,None
        for frame in reversed(route):
            source = path
            if policy["callers"]=="snapshot":
                from .range_links import path as checked_path
                source = checked_path(frame["sourceFile"])
                need(frame["targetFile"]==destination)
                for field in ("sourceName","targetName"):
                    key = frame[field]
                    need(type(key) is str and len(key)<=128 and key.isascii() and key.isidentifier())
                need(name is None or frame["targetName"]==name)
                destination,name = source,frame["sourceName"]
            else:
                need(not any(k in frame for k in ("sourceFile","targetFile","sourceName","targetName")))
            identity = (source,frame["owner"])
            need(identity not in occupied)
            occupied.append(identity)
            need(type(frame["expected"]) is int and frame["expected"]==expected)
            expected = _frame(frame,frame["at"],source,
                              allow_empty="domains" not in policy and policy["callers"]=="snapshot" and frame is route[0])
            calls.extend(verify(frame["program"],frame["at"]["byteOffset"],source,policy.get("helpers"),
                                expected_arity=frame["expected"]))
        key = tuple((f.get("sourceFile",path),f["at"]["byteOffset"]["start"]) for f in route)
        valid = expected==len(policy["domains"]) if "domains" in policy else expected in (0,1)
        need(key not in seen and valid,"duplicate or incomplete caller path")
        seen.add(key)
    return calls


def solve(program,routes,contract,lang=None):
    """The same root integer on two different call paths is two observations."""
    results = []
    pieces = []
    by_route = []
    machine = Machine(contract,lang)
    for index,route in enumerate(routes):
        parts = machine.parts(program,route)
        if not parts:
            by_route.append(0)
            continue
        domain = contract if route[0]["parameters"] else dict(contract,minParameter=0,maxParameter=0)
        result = summarize(parts,domain)
        results.append(result)
        by_route.append(result["reached"])
        pieces.extend([index,*piece] for piece in result["pieces"])
        limit(len(pieces)<=256)
    need(results,"no input reaches the observation from the local callers")
    totals = {key:sum(row[key] for row in results) for key in ("reached","below","above")}
    return dict(**totals,minimum=min(r["minimum"] for r in results),maximum=max(r["maximum"] for r in results),
                comparison="present" if totals["below"] or totals["above"] else "absent",
                pieces=pieces,reachedByRoute=by_route)


def publish(result,routes,policy):
    """Do not report an artificial integer input for a call with no formals."""
    constants = {i for i,route in enumerate(routes) if not route[0]["parameters"]}
    size = policy["maxParameter"]-policy["minParameter"]+1
    result["inputCountByRoute"] = [1 if i in constants else size for i in range(len(routes))]
    for piece in result["pieces"]:
        if piece[0] in constants:
            need(piece[1:3]==[0,0])
            piece[1:3] = [None,None]
    for key in ("firstTrue","firstFalse","firstUnknown","firstReached","firstNotReached",
                "firstMismatch","firstZero"):
        example = result.get(key)
        if example and example["route"] in constants:
            example["input"] = None
