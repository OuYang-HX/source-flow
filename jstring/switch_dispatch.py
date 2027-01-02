"""Input-specific switch coverage and transfers under finite integer contracts."""
from . import switch_program, switch_routes
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .guarded_range import _program_sites
from .integer_contract import Tuples, domains_for
from .model import children
from .range_program import need
from .range_syntax import Expansion, Lower
from .shape_schema import digest
from .structure import position


NOTES = ["independent signed int32 input intervals, last parameter varies fastest",
         "ordinary integer locals without implicit effects or preprocessing",
         "one dispatch per reached input, case labels tested before the default",
         "crossings count inputs visiting two or more nonempty bodies, regardless of intent"]


def bind(obj):
    from .contracts import _require, _shape
    _require(type(obj) is dict,"expected an integer switch contract")
    _shape(obj,"domains","property")
    _require(obj["property"] in ("unhandled","crosses"),"expected unhandled or crosses")
    return dict(property=obj["property"],domains=domains_for(obj))


def unknown(reason):
    return dict(kind="switch-dispatch",status="unsupported",comparison="unknown",
                complete=False,reasons=[reason],assumptions=[])


def _lower(flow,file,node,unit):
    clauses = switch_routes._selection(flow,file,node,unit)
    # A jump can enter from elsewhere. A lexical declaration in a later arm
    # can hide an outer binding even before that declaration executes.
    pending = [unit.node]
    while pending:
        part = pending.pop()
        need(part.type!="goto_statement","nonlocal switch entry")
        if node.start_byte<=part.start_byte<node.end_byte:
            need(part.type not in ("lexical_declaration","class_declaration","function_declaration",
                 "local_variable_declaration","declaration","short_var_declaration","var_declaration",
                 "const_declaration","type_declaration","continue_statement"),
                 "switch-local bindings or external control transfers")
        pending.extend(children(part))
    focus = switch_program.selector(node)
    lower = Lower(unit.node,unit.lang,node,expansion=Expansion(None,True),inner=True,
                  focus=focus,context="dispatch")
    program = lower.program()
    arms = switch_program.lower_arms(lower,clauses)
    return dict(parameters=lower.formals,selector=position(focus),program=program,arms=arms)


class _Dispatch(Tuples):
    def observation(self,values,index,arrival):
        need(len(values)==1 and values[0][0]==0 and not arrival)
        return values[0][1],self.env

    def argument(self,arg,state,selected):
        self.env = state[2]
        return super().argument(arg,state,selected)


def _solve(ev,site,lang,path,policy):
    from .review_observations import _point
    need(lang in switch_routes._LANGUAGE and type(ev["parameters"]) is list
         and len(ev["parameters"])==len(policy["domains"]),"switch parameter arity mismatch")
    end = 0
    for p in ev["parameters"]:
        need(_point(p,path) and end<=p["byteOffset"]["start"])
        end = p["byteOffset"]["end"]
    need(end<=site["byteOffset"]["start"])
    _program_sites(ev["program"],site["byteOffset"],path,None,expected_arity=1,
                   capture=(0,ev["selector"]),context="dispatch")
    arms = ev["arms"]
    keys,default = switch_program.validate(arms,lang,site,ev["selector"],path)
    machine = _Dispatch(policy,lang,arity=1)
    machine.run(ev["program"],machine.inputs())
    entries,visits = [0]*len(arms),[0]*len(arms)
    reached = crosses = unhandled = 0
    first_gap = first_cross = None
    prior = -1
    for lo,hi,(value,env) in sorted(machine.reached):
        need(prior<lo<=hi<len(machine.grid))
        prior = hi
        start = keys.get(value,default)
        for n in range(lo,hi+1):
            reached += 1
            if start is None:
                unhandled += 1
                if first_gap is None:
                    first_gap = dict(inputs=list(machine.grid[n]),selector=value)
                continue
            entries[start] += 1
            trace = switch_program.walk(machine,arms,start,(n,n,env))
            for k in trace:
                visits[k] += 1
            if len(trace)>1:
                crosses += 1
                if first_cross is None:
                    first_cross = dict(inputs=list(machine.grid[n]),selector=value,entry=start,bodies=trace)
    need(reached,"no input reaches the selected switch")
    counts = dict(unhandled=unhandled,crosses=crosses)
    return dict(**counts,comparison="present" if counts[policy["property"]] else "absent",
                total=len(machine.grid),reached=reached,hasDefault=default is not None,entries=entries,
                visits=visits,firstUnhandled=first_gap,firstCrossing=first_cross)


def describe(flow,file,node,unit,*,contract):
    try:
        proof = _lower(flow,file,node,unit)
        site = _at(file,node)
        answer = _solve(proof,site,unit.lang,file,contract)
        result = dict(kind="switch-dispatch",status="solved",complete=True,assumptions=NOTES[:],
                      site=site,policy=contract,reasons=[],**proof,**answer)
        result["evidenceTag"] = digest(result)
        return result
    except (Unsupported,Exhausted) as exc:
        return dict(unknown(str(exc)),status=exc.reason.value)
    except (IndexLimit,RecursionError):
        return dict(unknown("switch nesting or input limit exceeded"),status="exhausted")
    except (switch_routes._Unknown,_Unknown,Unresolved) as exc:
        if str(exc)==switch_routes._LIMIT:
            return dict(unknown(str(exc)),status="exhausted")
        return unknown(str(exc) or "unresolved integer switch")


def check(f,side,path):
    from .review_inputs import _site
    if f.get("comparison")=="present":
        return "switch-witness",None
    try:
        policy = bind(f["policy"])
        at = f["site"]
        need(_site(at) and at["file"]==path and at["line"]==side["line"]
             and at["byteOffset"]==side["byteOffset"] and f["assumptions"]==NOTES
             and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        result = _solve(f,at,side["language"],path,policy)
        need(result["comparison"]=="absent" and digest(result)==digest({k:f[k] for k in result}))
        return None,policy
    except (ValueError,AttributeError,IndexError,KeyError,TypeError,RecursionError):
        return "unverified",None
