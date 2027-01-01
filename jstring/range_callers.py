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


def lower_routes(owner,lang,table,shared,arity):
    routes = []
    for path in _paths(owner,lang,table):
        route = []
        expected = arity
        for index in reversed(range(len(path))):
            caller,call = path[index]
            lower = Lower(caller,lang,call,expansion=shared,inner=index>0)
            _,args = handle_syntax.call(call,lang)
            need(len(args)==expected,"local call arity mismatch")
            route.append(dict(owner=position(caller),parameters=lower.formals,at=position(call),
                              expected=expected,program=lower.program()))
            expected = lower.arity
        routes.append(list(reversed(route)))
    return routes


def _inside(owner,point):
    outer,inner = owner["byteOffset"],point["byteOffset"]
    return outer["start"]<inner["start"]<inner["end"]<=outer["end"]


def _frame(frame,site,path):
    from .review_observations import _point
    owner,params = frame["owner"],frame["parameters"]
    need(_point(owner,path) and type(params) is list and 1<=len(params)<=8)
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
        occupied = [evidence["owner"]]
        expected = arity
        for frame in reversed(route):
            need(frame["owner"] not in occupied)
            occupied.append(frame["owner"])
            need(type(frame["expected"]) is int and frame["expected"]==expected)
            expected = _frame(frame,frame["at"],path)
            calls.extend(verify(frame["program"],frame["at"]["byteOffset"],path,"helpers" in policy,
                                expected_arity=frame["expected"]))
        key = tuple(f["at"]["byteOffset"]["start"] for f in route)
        need(key not in seen and expected==1,"duplicate or incomplete caller path")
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
        result = summarize(parts,contract)
        results.append(result)
        by_route.append(result["reached"])
        pieces.extend([index,*piece] for piece in result["pieces"])
        limit(len(pieces)<=256)
    need(results,"no input reaches the observation from the local callers")
    totals = {key:sum(row[key] for row in results) for key in ("reached","below","above")}
    return dict(**totals,minimum=min(r["minimum"] for r in results),maximum=max(r["maximum"] for r in results),
                comparison="present" if totals["below"] or totals["above"] else "absent",
                pieces=pieces,reachedByRoute=by_route)
