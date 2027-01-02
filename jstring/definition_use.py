"""A first-read question about an exact local write, before its next replacement."""
import re

from .argument_sources import _CALL, _LANGUAGES
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import Unresolved
from .event_order import _Unknown as ShapeIssue
from .handle_syntax import call
from .ir import contains
from .predicates import declared
from .range_program import need
from .read_obligations import ReadObligations, _Unknown, _MAX_EVIDENCE
from .shape_schema import digest
from .structure import position

NOTES = ["first direct read of one completed local write, not transitive use or removability",
         "ordinary by-value scalar bindings, primitive dynamic inputs, direct eager calls with stable names",
         "all structural continuations, no implicit exceptions or hidden access, a read-free cycle may avoid a read"]
_MAX = 512
_WRITE = {"assignment","assignment_expression","assignment_statement","short_var_declaration",
          "variable_declarator","init_declarator","declaration","let_declaration","var_spec",
          "var_declaration","variable_declaration","lexical_declaration","local_variable_declaration",
          "expression_statement","update_expression","augmented_assignment","compound_assignment_expr"}


def bind(obj):
    from .contracts import _require
    _require(obj.get("property") in ("unused","may-drop") and obj.keys()<={"property","selection"}
             and obj.get("selection","target") in ("target","write"),"expected unused or may-drop at a target or write")
    return dict(obj)


def unknown(reason):
    return dict(kind="definition-use",status="unsupported",complete=False,comparison="unknown",
                reasons=[reason],assumptions=[],usage="unknown",firstUses=[],stops=[])


class _Reads(ReadObligations):
    """An explicit primitive-input contract can admit comparisons in dynamic languages."""
    def __init__(self,reaching):
        super().__init__(reaching)
        if not self.reasons:
            self.plain.update(slot for slot in self.ir.params if declared(slot,self.ir.lang)=="dynamic")
            for code in self.ir.code:
                for ins in code:
                    if (ins.slot is not None and ins.slot==ins.action.target and ins.action.value is not None
                            and declared(ins.slot,self.ir.lang) in ("dynamic","infer")
                            and ins.action.value.type in ("identifier","integer","integer_literal","number","int_literal")
                            and (ins.action.value.type!="identifier"
                                 or self.ir.bindings.declaration(ins.action.value) in self.plain)):
                        self.plain.add(ins.slot)

    def _expression(self,node,reads):
        if node.type in _CALL:
            _,args = call(node,self.ir.lang)
            for arg in args:
                if super()._expression(arg,reads)!="plain":
                    raise _Unknown("possible effect inside a call argument")
            # All simple eager arguments are read before entering the body.
            # Do not claim a later access if the call does not finish.
            return "effect"
        return super()._expression(node,reads)


def _select(unit,node,selection):
    need(unit.lang in _LANGUAGES and not unit.node.has_error,"expected a local scalar write")
    if unit.node.descendant_count>8192 or unit.node.end_byte-unit.node.start_byte>262144:
        raise Exhausted("definition scope limit exceeded")
    reaching = unit.reaching
    if reaching.exhausted:
        raise Exhausted("reaching definition budget exceeded")
    if reaching.reasons:
        raise Unsupported(reaching.reasons[0])
    whole = selection=="write"
    need(node.type in _WRITE if whole else node.type=="identifier","expected a selected write or target identifier")
    choices = [(d,site) for d,site in zip(reaching.defs,reaching.def_nodes,strict=True)
               if contains(node,site) and d["kind"] in ("assignment","update")]
    need(len(choices)==1,"expected exactly one explicit definition")
    definition,site = choices[0]
    if whole:
        host = unit.ir.nodes[definition["block"]]
        need(contains(host,node) and (node==host or node==site.parent or node.parent==host),
             "expected one complete write")
    else:
        need(node==site,"expected a write target")
    return definition,site


def _events(model,capture):
    if len(capture)>_MAX:
        raise Exhausted("definition evidence budget exceeded")
    ids = {key:i for i,key in enumerate(capture)}
    events = []
    for (b,_),(kind,value) in capture.items():
        node = model.ir.nodes[b]
        extra = {}
        if kind=="read":
            node = model.reaching.use_nodes[value]
        elif kind=="exit":
            while node.child_count:
                node = node.child(node.child_count-1)
        elif kind=="overwrite":
            node = value
        else:
            extra["next"] = [ids[k] for k in value]
        events.append(dict(kind=kind,at=position(node),**extra))
    return events


def replay(events,path,question):
    from .review_observations import _point
    need(type(events) is list and 1<=len(events)<=_MAX)
    visited,active,reads,stops = set(),set(),set(),set()
    stack,route,loss = [(0,False)],[],[]
    while stack:
        pc,leaving = stack.pop()
        if leaving:
            route.pop()
            active.remove(pc)
            visited.add(pc)
            continue
        if pc in visited:
            continue
        if pc in active:
            stops.add((pc,"cycle"))
            if not loss:
                loss = [*route,pc]
            continue
        e = events[pc]
        need(type(e) is dict and _point(e["at"],path))
        kind = e["kind"]
        active.add(pc)
        route.append(pc)
        stack.append((pc,True))
        if kind=="flow":
            targets = e["next"]
            need(e.keys()=={"kind","at","next"} and type(targets) is list and 1<=len(targets)<=64
                 and all(type(k) is int and 0<=k<len(events) for k in targets))
            stack.extend((k,False) for k in targets)
        else:
            need(e.keys()=={"kind","at"} and kind in ("read","overwrite","exit"))
            if kind=="read":
                reads.add(pc)
            else:
                stops.add((pc,kind))
                if not loss:
                    loss = route.copy()
    need(len(visited)==len(events) and 1<=len(reads)+len(stops)<=_MAX_EVIDENCE)
    usage = "never" if not reads else "may" if stops else "must"
    present = not reads if question=="unused" else bool(stops)
    return dict(usage=usage,comparison="present" if present else "absent",lossPath=loss,
                firstUses=[events[k]["at"] for k in sorted(reads)],
                stops=[dict(events[k]["at"],kind=reason) for k,reason in sorted(stops)])


def _tag(f):
    return digest([f[k] for k in ("site","definition","binding","operation","events","policy")])


def describe(flow,file,node,unit,*,contract):
    try:
        definition,name = _select(unit,node,contract.get("selection","target"))
        model = _Reads(unit.reaching)
        if model.reasons:
            raise Unsupported(model.reasons[0])
        capture = {}
        row = model._search(definition,name,capture=capture)
        events = _events(model,capture)
        answer = replay(events,file,contract["property"])
        need(answer["usage"]==row["status"],"inconsistent first-read evidence")
        f = dict(**answer,kind="definition-use",status="solved",complete=True,policy=contract,
                 site=_at(file,node),definition=position(name),operation=definition["kind"],
                 binding=digest([name.text.decode()]),events=events,reasons=[],assumptions=list(NOTES))
        f["useTag"] = _tag(f)
        return f
    except (_Unknown,ShapeIssue,Unresolved,Unsupported) as exc:
        reason = str(exc) or "unsupported local read"
        return dict(unknown(reason),status="exhausted" if "limit exceeded" in reason else "unsupported")
    except (RecursionError,Exhausted) as exc:
        return dict(unknown(str(exc) or "definition depth exceeded"),status="exhausted")


def check(f,side,path):
    from .review_inputs import _site
    from .review_observations import _point
    if f.get("comparison")=="present":
        return "unused",None
    try:
        policy = bind(f["policy"])
        at,definition = f["site"],f["definition"]
        need(side["language"] in _LANGUAGES and _site(at) and at["file"]==path and _point(definition,path)
             and at["byteOffset"]==side["byteOffset"] and at["line"]==side["line"]
             and f["operation"] in ("assignment","update") and f["assumptions"]==NOTES
             and type(f["binding"]) is str and re.fullmatch("[0-9a-f]{64}",f["binding"]) and f["useTag"]==_tag(f))
        a,b = at["byteOffset"],definition["byteOffset"]
        need(a["start"]<=b["start"]<b["end"]<=a["end"] and
             (policy.get("selection")=="write" or at==dict(definition,file=path)))
        result = replay(f["events"],path,policy["property"])
        need(result["comparison"]=="absent" and digest(result)==digest({k:f[k] for k in result}))
        return None,(policy,f["operation"],f["binding"])
    except (KeyError,TypeError,ValueError,IndexError,AttributeError,RecursionError):
        return "unverified",None
