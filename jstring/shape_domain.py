"""Finite equality classes and order partitions local to a single call."""
from bisect import bisect_left

from .decision_errors import Unsupported
from .shape_schema import NODES, limit, need

BOUNDS = ("minimum","maximum","exclusiveMinimum","exclusiveMaximum")
ANNOTATIONS = ("format","title","description","default","deprecated","readOnly","writeOnly",
               "examples","contentMediaType","contentEncoding","contentSchema")


def annotation(name,value,replay):
    """The standard dialect treats format and content as non-asserting."""
    if replay:
        need(value is None)
    elif name in ("deprecated","readOnly","writeOnly"):
        need(type(value) is bool)
    elif name=="examples":
        need(type(value) is list)
    elif name=="contentSchema":
        need(type(value) in (dict,bool))
    elif name!="default":
        need(type(value) is str)


def identity(x):
    """Validated trees only. Object field order has no bearing on equality."""
    if x[0]=="array":
        return x[0],tuple(identity(v) for v in x[1])
    if x[0]=="object":
        return x[0],tuple(sorted((k,identity(v)) for k,_,v in x[1]))
    return tuple(x)


class Domain:
    def __init__(self,replay):
        self.replay = replay
        self.annotations = set()
        self.active = False
        self.patterns = None
        self.document = None
        self.values = []
        self.slots = set()
        self.bounds = set()
        self.divisors = set()

    def literal(self,value):
        if self.replay:
            need(type(value) is int and 0<=value<NODES and value not in self.slots)
            self.slots.add(value)
            return value
        limit(len(self.values)<NODES)
        self.values.append(value)
        return len(self.values)-1

    def pattern(self,value):
        if self.patterns is None:
            from .shape_patterns import Patterns
            self.patterns = Patterns(self.replay)
            self.active = True
        return self.patterns.register(value)

    def keyword(self,key,value):
        if key=="pattern":
            return self.pattern(value)
        if key in ANNOTATIONS:
            annotation(key,value,self.replay)
            self.annotations.add(key)
            return None
        if key in ("const","enum"):
            self.active = True
        if key=="const":
            return self.literal(value)
        if key=="enum":
            need(type(value) is list)
            return [self.literal(v) for v in value]
        if key=="uniqueItems":
            need(type(value) is bool)
            self.active |= value
        elif key in BOUNDS or key=="multipleOf":
            need(type(value) is int and abs(value)<2**53)
            self.active = True
            if key=="multipleOf":
                need(value>0)
                self.divisors.add(value)
                limit(len(self.divisors)<=48)
            else:
                self.bounds.add(value)
        else:
            raise Unsupported("unsupported schema keyword")
        return value

    def prepare(self):
        self.cuts = sorted(self.bounds)
        self.ranks = {v:2*i+1 for i,v in enumerate(self.cuts)}
        self.bits = {v:1<<i for i,v in enumerate(sorted(self.divisors))}

    def project(self,value,fields):
        from .shape_source import project
        if not self.active:
            return project(value,fields),None
        self.prepare()
        self.fields = fields
        self.bools = {}
        self.numeric = {}
        self.rows = []
        constants = [project(v,fields,self) for v in self.values]
        shape = project(value,fields,self)
        projected = dict(constants=constants,numbers=self.rows)
        if self.patterns is not None:
            projected["matches"] = self.patterns.project(fields)
        return shape,projected

    def name(self,value):
        key = self.fields.setdefault(value,"k"+str(len(self.fields)))
        limit(len(self.fields)<=NODES)
        return key

    def atom(self,v):
        if type(v) is str:
            return ["string",len(v),int(self.name(v)[1:])]
        if type(v) is bool:
            return ["boolean",self.bools.setdefault(v,len(self.bools))]
        kind = "integer" if type(v) is int else "number"
        need(type(v) in (int,float))
        if v not in self.numeric:
            limit(len(self.rows)<NODES)
            rank = self.ranks.get(v,2*bisect_left(self.cuts,v))
            mask = sum(bit for div,bit in self.bits.items() if type(v) is int and v%div==0)
            self.numeric[v] = len(self.rows)
            self.rows.append([kind,rank,mask])
        return [kind,self.numeric[v]]

    def bind(self,data,lengths):
        if not self.active:
            need(data is None)
            return []
        self.prepare()
        keys = {"constants","numbers"}
        if self.patterns is not None:
            keys.add("matches")
        need(type(data) is dict and data.keys()==keys)
        if self.patterns is not None:
            need(type(lengths) is list and len(lengths)<=NODES)
            self.patterns.bind(data["matches"],len(lengths))
        constants,self.rows = data["constants"],data["numbers"]
        need(type(constants) is list and len(constants)<=NODES and type(self.rows) is list
             and len(self.rows)<=NODES)
        if self.replay:
            need(self.slots==set(range(len(constants))))
        else:
            need(len(self.values)==len(constants))
        for row in self.rows:
            need(type(row) is list and len(row)==3)
            kind,rank,mask = row
            need(type(kind) is str and kind in ("integer","number")
                 and type(rank) is int and 0<=rank<=2*len(self.cuts)
                 and type(mask) is int and 0<=mask<1<<len(self.bits))
            if kind=="number":
                need(not rank%2 and not mask)
            if rank%2:
                n = self.cuts[rank//2]
                need(mask==sum(bit for div,bit in self.bits.items() if n%div==0))
        return constants

    def validate_atom(self,x,lengths):
        kind = x[0]
        if kind=="string":
            need(len(x)==3 and type(x[1]) is int and type(x[2]) is int
                 and 0<=x[2]<len(lengths) and x[1]==lengths[x[2]])
        elif kind=="null":
            need(len(x)==1)
        else:
            need(len(x)==2 and type(x[1]) is int)
            if kind=="boolean":
                need(x[1] in (0,1))
            else:
                need(0<=x[1]<len(self.rows) and self.rows[x[1]][0]==kind)

    def failure(self,s,x):
        if x[0]=="string" and "pattern" in s and not self.patterns.matches(x[2],s["pattern"]):
            return "pattern"
        if "const" in s and identity(x)!=self.keys[s["const"]]:
            return "const"
        if "enum" in s:
            key = identity(x)
            if not any(key==self.keys[j] for j in s["enum"]):
                return "enum"
        if x[0]=="array" and s.get("uniqueItems") and len({identity(v) for v in x[1]})<len(x[1]):
            return "uniqueItems"
        if x[0] in ("integer","number"):
            _,rank,mask = self.rows[x[1]]
            if "minimum" in s and rank<self.ranks[s["minimum"]]:
                return "minimum"
            if "maximum" in s and rank>self.ranks[s["maximum"]]:
                return "maximum"
            if "exclusiveMinimum" in s and rank<=self.ranks[s["exclusiveMinimum"]]:
                return "exclusiveMinimum"
            if "exclusiveMaximum" in s and rank>=self.ranks[s["exclusiveMaximum"]]:
                return "exclusiveMaximum"
            if "multipleOf" in s and not mask & self.bits[s["multipleOf"]]:
                return "multipleOf"
        return None
