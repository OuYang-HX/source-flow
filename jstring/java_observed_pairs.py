"""Java argument identity. Compare the two references at each individual visit."""
from collections import Counter

from . import java_transfers
from .arguments import _at
from .completion_heap import Completion
from .decision_errors import Exhausted,Unsupported
from .direct_calls import IndexLimit,Unresolved,_require,arguments,parameters
from .guard_values import UnmodeledCondition
from .java_active_members import ActiveMembers
from .java_caught_references import CaughtReferences
from .java_reference_arrays import ReferenceArrays
from .java_observed_types import ObservedTypes
from .model import children
from .object_paths import (_Capacity,_REFS,_UNKNOWN,_VOID,_base,_field,_kind,_limit,_name)
from .structure import SyntaxIndexExhausted
from .symbols import Owner,_modifiers
from .typed_calls import TypedCalls

NOTES = ["ordinary closed Java sources, one named static entry and standard java.lang bindings",
         "independent Boolean inputs, opaque external references, no hidden effects or asynchronous failures",
         "the supplied observation role evaluates two arguments left to right and returns normally without effects",
         "compare references within each visit, distinguish allocations by site, call context and visit"]


def bind(obj):
    from .call_contexts import _IDENTIFIER
    from .contracts import _require as valid,_shape
    _shape(obj,"scope","entry","observer")
    valid(type(obj["entry"]) is str and len(obj["entry"])<=256 and _IDENTIFIER.fullmatch(obj["entry"])
          and type(obj["observer"]) is str and len(obj["observer"])<=256
          and obj["observer"].count(".")<=1 and obj["observer"]!=obj["entry"]
          and all(_IDENTIFIER.fullmatch(k) for k in obj["observer"].split(".")),
          "expected a simple entry and a two-argument observation role")
    return dict(obj)


def _entry(selected,name):
    root = selected
    while root.parent:
        root = root.parent
    _limit(root.descendant_count<=16384,"entry lookup limit exceeded")
    _require(not root.has_error,"incomplete Java source")
    found = [m for owner in children(root) if owner.type=="class_declaration"
             for m in children(_field(owner,"body")) if m.type=="method_declaration"
             and _name(_field(m,"name"))==name]
    _require(len(found)==1 and "static" in _modifiers(found[0]),"expected one static entry")
    return found[0]


class Observations(CaughtReferences,ObservedTypes,ReferenceArrays,ActiveMembers,Completion):
    def __init__(self,flow,file,node,contract,*,share=False):
        super().__init__(flow)
        self.file,self.selected = file,node
        self.qualifier,_,self.role = contract["observer"].rpartition(".")
        self.observations = []
        self.neighbors = {} if share else None
        self.extra = 0

    def observer(self,node):
        if node.type!="method_invocation" or _name(_field(node,"name"))!=self.role:
            return False
        base = node.child_by_field_name("object")
        if base is None:
            return not self.qualifier
        return base.type=="identifier" and _name(base)==self.qualifier

    def observe(self,frame,node,depth):
        _require(node.parent.type=="expression_statement" and children(node.parent)==[node]
                 and not node.child_by_field_name("type_arguments"),"expected a standalone observation")
        if self.qualifier:
            target = self.qualifier_owner(frame,_field(node,"object"))
            _require(isinstance(target,Owner),"unconfirmed observation class")
            info = self.metadata(target)
            _require(not info.initializers and len(self.hierarchy.lineage(target))==1,
                     "effectful observation class")
        else:
            info = self.lexical(frame,self.role,method=True)
        methods = info.methods.get(self.role,())
        if methods or self.qualifier:
            _require(len(methods)==1,"ambiguous observation method")
            method, = methods
            params = parameters(method,"java")
            _require("static" in _modifiers(method) and not _modifiers(method) & {"native","synchronized"}
                     and not method.child_by_field_name("type_parameters")
                     and _field(method,"type").type=="void_type" and len(params)==2
                     and all(_kind(p)=="reference" for p in params)
                     and not children(_field(method,"body")),"expected an empty two-reference observer")
            self.visible(frame.owner,info.owner,method)
        args = arguments(node,"java")
        _require(len(args)==2,"expected two reference operands")
        pair = [self.expr(frame,x,depth+1) for x in args]
        if frame.file!=self.file or node!=self.selected and self.neighbors is None:
            return _VOID
        known = all(isinstance(x,_REFS) and x in self.allocations for x in pair)
        if node==self.selected:
            rows = self.observations
            _limit(len(rows)<256,"observation limit exceeded")
            _require(known,"null or unresolved observation operand")
        else:
            # Gathering siblings is optional. Never change the selected
            # answer's work budget or save a truncated trace as complete.
            self.extra += 1
            if self.extra>512:
                self.neighbors = None
                return _VOID
            rows = self.neighbors.setdefault(node,[])
            if not known or rows is None or len(rows)>=256:
                self.neighbors[node] = None
                return _VOID
        left,right = (self.allocations[x][0] for x in pair)
        rows.append(dict(mask=self.mask,left=left,right=right,
                         context=[_at(self.sites[call],call) for call in frame.context]))
        return _VOID

    def invoke(self,frame,node,depth):
        if self.observer(node):
            return self.observe(frame,node,depth)
        return super().invoke(frame,node,depth)

    def allocate(self,frame,node,depth):
        hint = _field(node,"type")
        if self.is_object(frame,hint):
            args = _field(node,"arguments")
            _require(children(node)==[hint,args] and not children(args),"expected plain Object constructor")
            return self.leaf(frame,node,None)
        ref = super().allocate(frame,node,depth)
        _limit(self.leaves+len(self.heap)<=32,"observation heap limit exceeded")
        return ref

    def analyze(self,entry):
        _require(self.observer(self.selected),"select the entire observation call")
        method = _entry(self.selected,entry)
        _,_,params = self.method(self.file,method)
        flags = [p for p in params if _kind(p)=="boolean_type"]
        _limit(len(flags)<=5,"Boolean path limit exceeded")
        _require(all(_kind(p) in ("boolean_type","reference") for p in params),"unsupported entry parameter")
        for self.mask in range(1<<len(flags)):
            self.heap,self.slots,self.invocations,self.leaves = {},0,0,0
            self.arrays = {}
            self.shared,self.outers,self.visits = {},{},Counter()
            bits = {p:bool(self.mask & (1<<i)) for i,p in enumerate(flags)}
            actuals = [bits.get(p,_UNKNOWN) for p in params]
            try:
                self.run(self.file,method,actuals,None,())
            except java_transfers.Raised as exc:
                self.outcomes.append(dict(mask=self.mask,outcome="raised",exception=exc.name))
            else:
                self.outcomes.append(dict(mask=self.mask,outcome="completed"))
        _require(self.observations,"no reaching observation")
        return dict(complete=True,entry=_at(self.file,method),
                    inputFlags=[_at(self.file,f) for f in flags],outcomes=self.outcomes,
                    allocations=[self.allocation(ref,i,info) for ref,(i,info) in self.allocations.items()],
                    calls=[dict(site=_at(f,n),target=_at(t,d)) for f,n,t,d in self.calls],
                    fields=[dict(site=_at(f,n),declaration=_at(t,d),kind="write" if w else "read")
                            for f,n,t,d,w in dict.fromkeys((*self.fields,*self.static_sites))])


def _trace(flow,file,node,contract,plans):
    key = file,contract["entry"],contract["observer"]
    if plans is not None and key in plans:
        record,sites = plans[key]
        if rows := sites.get(node):
            plans[key] = plans.pop(key)
            return record,rows
    query = Observations(flow,file,node,contract,share=plans is not None)
    record = query.analyze(contract["entry"])
    if plans is not None:
        sites = query.neighbors or {}
        sites[node] = query.observations
        plans[key] = record,sites
        if len(plans)>4:
            del plans[next(iter(plans))]
    return record,query.observations


def describe(flow,file,node,unit,*,contract,_plans=None):
    result = dict(_base(node),scope="arguments",point="arguments",relation="unknown",observations=[],
                  status="unsupported",assumptions=list(NOTES),reasons=[])
    try:
        _require(unit and unit.lang=="java" and isinstance(flow.resolver,TypedCalls),"expected a Java observation")
        record,rows = _trace(flow,file,node,contract,_plans)
        same = {e["left"]==e["right"] for e in rows}
        relation = "may" if len(same)>1 else "must" if True in same else "distinct"
        result.update(record,status="solved",relation=relation,observations=rows)
    except (IndexLimit,_Capacity,SyntaxIndexExhausted,Exhausted,RecursionError) as exc:
        result.update(status="exhausted",reasons=[str(exc) or "observation budget exceeded"])
    except (Unsupported,Unresolved,UnmodeledCondition) as exc:
        result.update(reasons=[str(exc) or "unresolved argument identity"])
    return result
