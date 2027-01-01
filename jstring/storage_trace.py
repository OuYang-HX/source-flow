"""Replay a closed sequence of array allocations, pointer copies and strong updates."""
from .decision_errors import Exhausted, Unsupported


def _need(ok):
    if not ok:
        raise Unsupported("unconfirmed storage identity or extent")


def _index(n,limit):
    _need(type(n) is int and 0<=n<limit)
    return n


class Storage:
    """An address consists of an allocation number and a checked element offset."""

    def __init__(self):
        self.bindings = []
        self.declarations = []
        self.objects = []
        self.pointers = set()
        self.cells = 0

    def address(self,operand):
        _need(type(operand) is dict and operand.keys()=={"slot","offset"})
        i = _index(operand["slot"],len(self.bindings))
        obj,base = self.bindings[i]
        extent = len(self.objects[obj]["slots"])
        return obj,base+_index(operand["offset"],extent-base)

    def step(self,event):
        op = event["op"]
        target = event["slot"]
        if op=="store":
            _need(event.keys()=={"op","at","slot","offset"})
            self.address(dict(slot=target,offset=event["offset"]))
            return
        if op=="rebind":
            _need(event.keys()=={"op","at","slot","from"})
            _need(_index(target,len(self.bindings)) in self.pointers)
            self.bindings[target] = self.address(event["from"])
            return
        _need(type(target) is int and target==len(self.bindings))
        if op=="allocate":
            _need(event.keys()=={"op","at","slot","extent","duration"})
            n = event["extent"]
            _need(type(n) is int and n>0 and event["duration"] in ("automatic","static"))
            if len(self.objects)>=64 or n>64 or self.cells+n>128:
                raise Exhausted("array storage limit exceeded")
            self.cells += n
            address = len(self.objects),0
            self.objects.append(dict(event["at"],slots=[None]*n,children=[],duration=event["duration"]))
        else:
            _need(op=="bind" and event.keys()=={"op","at","slot","from"})
            address = self.address(event["from"])
            self.pointers.add(target)
        self.bindings.append(address)
        self.declarations.append(event["at"])

    def proof(self,origin,exposed,selection):
        left,a = self.address(origin)
        right,b = self.address(exposed)
        if selection=="return":
            _need(self.objects[right]["duration"]=="static")
        same = left==right
        objects = [self.objects[left]] if same else [self.objects[left],self.objects[right]]
        return dict(origin=self.declarations[origin["slot"]],objects=objects,roots=[0,len(objects)-1],
                    offsets=[a,b],shared=[0] if same else [],relation="same" if same else "separate",
                    comparison="present" if same else "absent")


def replay(trace,selection,scope,site,origin_argument=None):
    """Only source order and anonymous slot numbers travel in the report."""
    _need(type(trace) is dict and trace.keys()=={"steps","origin","exposed","arguments"})
    steps = trace["steps"]
    _need(type(steps) is list and steps)
    if len(steps)>128:
        raise Exhausted("array prefix limit exceeded")
    store = Storage()
    previous = scope["byteOffset"]["start"]
    for event in steps:
        _need(type(event) is dict and type(event["at"]) is dict)
        pos = event["at"]
        _need(pos.keys()=={"line","byteOffset"} and type(pos["line"]) is int
              and scope["line"]<=pos["line"]<=site["line"])
        where = pos["byteOffset"]
        _need(type(where) is dict and where.keys()=={"start","end"}
              and type(where["start"]) is type(where["end"]) is int
              and previous<=where["start"]<where["end"]<=site["byteOffset"]["start"])
        previous = where["end"]
        store.step(event)
    args = trace["arguments"]
    _need(type(args) is list and 1<=len(args)<=8)
    pick = _index(trace["exposed"],len(args))
    _need(selection=="argument" or selection=="return" and len(args)==1)
    for arg in args:
        if arg is not None:
            store.address(arg)
    origin = dict(slot=trace["origin"],offset=0)
    if origin_argument is not None:
        origin = args[_index(origin_argument,len(args))]
        _need(selection=="argument" and origin_argument!=pick and origin is not None
              and type(trace["origin"]) is int and trace["origin"]==origin["slot"])
    return store.proof(origin,args[pick],selection)
