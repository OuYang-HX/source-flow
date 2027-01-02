"""Instantiate pure, linked integer helpers without conflating formal slots."""
from .arguments import _at
from .control_prefix import prefix
from .direct_calls import parameters
from .model import children
from .range_links import declarations, path
from .range_program import need
from .ticket_returns import _return_expression, _signature
from .value_numbers import Numbers, Syntax, limit


NOTE = "only explicit linked integer helpers with straight-line locals, no dispatch or loading effects"
_MAX = 24


class Links:
    def __init__(self,flow,file,unit,contract):
        self.flow,self.file,self.lang = flow,path(file),unit.lang
        self.book = declarations(flow.ev,file,unit.lang,unit.node,contract)[1].links
        self.constants,self.cache = {},{}
        self.calls = []
        self.active = {unit.node}

    def capture(self,caller,node,depth):
        key = caller.frame,node
        if key in self.cache:
            return ["call",self.cache[key]]
        limit(len(self.active)<=6 and len(self.calls)<_MAX)
        names = {slot.text for slot in caller.ir.slots}
        fn,_,args = self.book.resolve(caller.ir.node,node,names)
        params = parameters(fn,self.lang)
        need(fn not in self.active and len(params)==len(args)<=8,"recursive or incompatible integer helper")
        body = _signature(fn,self.lang,params,exported=True)
        statements = children(body)
        if self.lang=="go" and len(statements)==1 and statements[0].type=="statement_list":
            statements = children(statements[0])
        need(statements,"missing integer return")
        returned = _return_expression(statements[-1],self.lang)
        current = self.file if caller.frame is None else self.calls[caller.frame]["target"]["file"]
        target_file = path(self.book.file_of(fn))
        token = self.cache[key] = len(self.calls)
        frame = dict(parent=caller.frame,site=_at(current,node),target=_at(target_file,fn),
                     returned=_at(target_file,returned),arguments=[],parameters=[],writes=[])
        self.calls.append(frame)
        frame["arguments"] = [caller.value(arg,depth+1) for arg in args]
        self.active.add(fn)
        unit = self.flow.unit_for(fn,self.lang)
        local = Syntax(unit,self,token)
        ir = local.ir
        frame["slots"] = local.bindings()
        frame["parameters"] = [ir.slots[p] for p in params]
        _,order = prefix(unit,returned)
        for b in order[:-1]:
            need(ir.blocks[b]["kind"] in ("entry","statement") and len(ir.succ[b])==1
                 and ir.succ[b][0][1]=="next","expected a straight-line helper")
            for ins in ir.code[b]:
                a = ins.action
                need(a.kind=="bind" and not ins.conditional and ins.slot in ir.slots and a.value is not None,
                     "expected a direct scalar assignment in the helper")
                frame["writes"].append(dict(slot=ir.slots[ins.slot],target=_at(target_file,a.target),
                                            value=local.value(a.value,0)))
        frame["value"] = local.value(returned,0)
        self.active.remove(fn)
        return ["call",token]


class LinkedNumbers(Numbers):
    def __init__(self,calls,file):
        from .review_inputs import _member,_site
        from .review_observations import _point
        super().__init__()
        self.calls,self.frame,self.used = calls,None,set()
        need(type(calls) is list)
        limit(len(calls)<=_MAX)
        for k,c in enumerate(calls):
            owner,site,decl = c["parent"],c["site"],c["target"]
            need(_site(decl) and _member(decl,c["returned"]) and _site(site))
            source = path(decl["file"])
            if owner is None:
                need(site["file"]==file)
            else:
                need(type(owner) is int and 0<=owner<k and _member(calls[owner]["target"],site))
            args,params,slots,writes = (c[key] for key in ("arguments","parameters","slots","writes"))
            need(all(type(items) is list for items in (args,params,slots,writes)) and len(slots)<=64
                 and len(args)==len(params)<=8 and all(type(x) is int for x in params)
                 and len(writes)<=256 and len(set(params))==len(params))
            for i,slot in enumerate(slots):
                need(slot["parameter"] is (i in params) and _point(slot["site"],source)
                     and _member(decl,dict(slot["site"],file=source)))
            need(params==[i for i,slot in enumerate(slots) if slot["parameter"]])
            need(all(slots[i]["site"]["byteOffset"]["end"]<=slots[j]["site"]["byteOffset"]["start"]
                     for i,j in zip(params,params[1:])))
            for write in writes:
                need(_member(decl,write["target"]) and type(write["slot"]) is int and 0<=write["slot"]<len(slots)
                     and write["target"]["byteOffset"]["end"]<=c["returned"]["byteOffset"]["start"])

    def evaluate(self,form,env,depth=0):
        if type(form) is not list or len(form)!=2 or form[0]!="call":
            return super().evaluate(form,env,depth)
        self.remaining -= 1
        limit(depth<=32 and self.remaining>=0)
        k = form[1]
        need(type(k) is int and 0<=k<len(self.calls),"invalid helper call")
        c = self.calls[k]
        need(c["parent"]==self.frame,"incorrect helper frame")
        self.used.add(k)
        local = [None]*len(c["slots"])
        for slot,arg in zip(c["parameters"],c["arguments"],strict=True):
            local[slot] = self.evaluate(arg,env,depth+1),None
        self.frame = k
        for write in c["writes"]:
            local[write["slot"]] = self.evaluate(write["value"],local,depth+1),None
        value = self.evaluate(c["value"],local,depth+1)
        self.frame = c["parent"]
        return value

    def complete(self):
        need(self.used==set(range(len(self.calls))),"unreachable helper evidence")
