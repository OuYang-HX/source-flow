"""Small, replayable storage semantics for fixed integer arrays, views and borrows."""
from .decision_errors import Exhausted
from .storage_trace import _index, _need


class Memory:
    def __init__(self,lang):
        self.rust = lang=="rust"
        self.objects = []
        self.names = []
        self.locations = []
        self.mutable = []
        self.loans = {}
        self.cells = 0

    def fresh(self,n,at,duration):
        _need(type(n) is int and n>0)
        if n>64 or self.cells+n>128 or len(self.objects)>=64:
            raise Exhausted("fixed array storage limit exceeded")
        self.cells += n
        self.objects.append(dict(at,slots=[None]*n,children=[],duration=duration))
        return len(self.objects)-1,"array"

    def extent(self,obj):
        return len(self.objects[obj]["slots"])

    def read(self,spec,at,*,existing=None):
        """Array assignment keeps the target object. Pointer assignment changes it."""
        _need(type(spec) is dict and spec.keys()=={"slot","mode"})
        slot = _index(spec["slot"],len(self.names))
        obj,kind = self.names[slot]
        mode = spec["mode"]
        if mode=="plain":
            if kind!="array":
                _need(kind!="exclusive")
                return obj,kind
            _need(self.loans.get(obj)!="exclusive")
            if existing is not None:
                _need(self.extent(obj)==self.extent(existing))
                return existing,"array"
            return self.fresh(self.extent(obj),at,"copy")
        _need(kind=="array")
        if self.rust:
            _need(mode in ("shared","exclusive"))
            _need(mode!="exclusive" or self.mutable[slot])
            _need(obj not in self.loans or mode==self.loans[obj]=="shared")
            self.loans[obj] = mode
        else:
            _need(mode in ("pointer","view"))
        return obj,mode

    def step(self,event):
        op,slot,at = event["op"],event["slot"],event["at"]
        if op in ("write","assign"):
            obj,kind = self.names[_index(slot,len(self.names))]
            if op=="write":
                _index(event["index"],self.extent(obj))
                _need(kind!="shared" and (kind!="array" or self.mutable[slot] and obj not in self.loans))
                return
            _need(self.mutable[slot] and (kind!="array" or obj not in self.loans))
            dest = self.read(event["source"],at,existing=obj if kind=="array" else None)
            _need(dest[1]==kind and (kind=="view" or self.extent(obj)==self.extent(dest[0])))
            self.names[slot] = dest
            return
        _need(type(slot) is int and slot==len(self.names) and type(event["mutable"]) is bool)
        _need(self.rust or event["mutable"])
        if op=="array":
            address = self.fresh(event["extent"],at,"local")
        else:
            _need(op=="bind")
            address = self.read(event["source"],at)
        self.names.append(address)
        self.locations.append(at)
        self.mutable.append(event["mutable"])

    def deliver(self,operands):
        delivered,used = [],{}
        for item in operands:
            spec = item["source"]
            if spec is None:
                delivered.append((None,"integer"))
                continue
            i = _index(spec["slot"],len(self.names))
            root,kind = self.names[i]
            if kind=="exclusive" and spec["mode"]=="plain":
                target = self.names[i]
            else:
                target = self.read(spec,item["at"])
            if self.rust:
                mode = target[1]
                _need(root not in used or "exclusive" not in (mode,used[root]))
                used[root] = mode
            delivered.append(target)
        return delivered


def _position(point,lower,upper):
    _need(type(point) is dict and point.keys()=={"line","byteOffset"}
          and type(point["line"]) is int and point["line"]>0)
    span = point["byteOffset"]
    _need(type(span) is dict and span.keys()=={"start","end"}
          and type(span["start"]) is type(span["end"]) is int
          and lower<=span["start"]<span["end"]<=upper)
    return span["end"]


def replay(lang,trace,scope,site,selection,argument,other):
    _need(type(trace) is dict and trace.keys()=={"steps","origin","arguments","result"})
    data = Memory(lang)
    steps,args = trace["steps"],trace["arguments"]
    _need(type(steps) is list and steps and type(args) is list and 1<=len(args)<=8)
    if len(steps)>128:
        raise Exhausted("fixed array prefix limit exceeded")
    pos = scope["byteOffset"]["start"]+1
    for step in steps:
        pos = _position(step["at"],pos,site["byteOffset"]["start"])
        data.step(step)
    pos = site["byteOffset"]["start"]+1
    for item in args:
        pos = _position(item["at"],pos,site["byteOffset"]["end"])
    values = data.deliver(args)
    pick = _index(argument,len(args)) if selection=="argument" else 0
    right,delivery = values[pick]
    _need(right is not None)
    result = trace["result"]
    if selection=="return":
        _need(argument is None and other is None and len(args)==1)
        _need(result==[delivery,data.extent(right)] and
              (delivery=="array" or lang=="go" and delivery in ("pointer","view")))
    else:
        _need(selection=="argument" and result is None)
    if other is None:
        source = _index(trace["origin"],len(data.names))
        left = data.names[source][0]
        origin = data.locations[source]
    else:
        _need(trace["origin"] is None and other!=pick)
        left = values[_index(other,len(args))][0]
        _need(left is not None)
        origin = args[other]["at"]
    same = left==right
    return dict(origin=origin,value=args[pick]["at"],delivery=delivery,
                objects=[data.objects[left]]+([] if same else [data.objects[right]]),
                roots=[0,int(not same)],shared=[0] if same else [],
                relation="same" if same else "separate",comparison="present" if same else "absent")
