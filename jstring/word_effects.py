"""An exact finite abstraction of unbounded words in a concatenation DAG.

Single-use inputs range over a reflexive transitive state relation. Repeated
inputs need one consistent transformation, not a fresh choice at each read.
"""
from itertools import product

from .decision_errors import Exhausted, Unsupported
from .invocation_vectors import incoming, vectors

_LIMIT = 262144
_CLASSES = 128
_ROWS = 4096
_COPY = ("read","group","return-argument","call-return")


def _need(ok):
    if not ok:
        raise Unsupported("expected a deterministic word effect and a single text definition")


def _limit(ok):
    if not ok:
        raise Exhausted("word effect limit exceeded")


def _bits(bits):
    while bits:
        bit = bits & -bits
        yield bit.bit_length()-1
        bits ^= bit


def _state_map(items,width):
    return (type(items) is list and len(items)==width
            and all(type(x) is int and 0<=x<width for x in items))


class _Effects:
    def __init__(self,nodes,proof,*,guards=None,project=True,entry=None):
        self.inputs = None
        self.guard_parameters = self.data_keys = None
        self.data_masks,self.guard_masks = [],[]
        self.pinned = ()
        self.gate = "1"
        if entry is not None:
            from .word_influence import Inputs
            self.inputs = Inputs(nodes,entry)
        self.project = project
        self.nodes = nodes
        self.remaining = _LIMIT
        self.count = 0
        self.classes = None
        self.relation = None
        _need(type(proof) is dict and proof.keys()=={"accepting","initial","generators","literals"})
        flags,initial = proof["accepting"],proof["initial"]
        _need(type(flags) is str and 1<=len(flags)<=16 and all(x in "01" for x in flags))
        self.output = self.width = len(flags)
        _need(type(initial) is int and 0<=initial<self.width)
        self.guards,self.feasible = [],0
        self.projected,self.max_maps = 0,0
        self.partitions = {}
        self.routes = None
        if type(guards) is dict and "routes" in guards:
            from .word_routes import Routes
            self.routes = Routes(nodes,guards)
            guards = self.routes.layout
        if guards is not None:
            self.path(guards)
        self.all_guards = tuple(self.guards)
        self.initial = initial
        self.final = sum(1<<i for i,b in enumerate(flags) if b=="1")
        transformations = proof["generators"]
        _need(type(transformations) is list and 1<=len(transformations)<=(65 if guards is not None else 17)
              and all(_state_map(t,self.width) for t in transformations))
        self.generators = [tuple(t) for t in transformations]
        _need(self.generators==sorted(set(self.generators)))
        literals = proof["literals"]
        keys = [i for i,row in enumerate(nodes) if row.get("kind")=="literal"
                and not (getattr(self,"flags",False) and row.get("literalKind")=="boolean")]
        _need(type(literals) is list and len(literals)==len(keys))
        self.fixed = {}
        for i,states in zip(keys,literals,strict=True):
            _need(_state_map(states,self.width))
            self.fixed[i] = tuple(1<<j for j in states)
        if self.guards:
            # Every generator and constant has to preserve the disjoint state spaces.
            bounds = [0,*(start for _,start,_ in self.guards),self.width]
            for action in transformations+literals:
                _need(all(lo<=action[k]<hi for lo,hi in zip(bounds,bounds[1:])
                          for k in range(lo,hi)))

    def valid_operand(self,index,key):
        # Linked operands are scoped and checked against each predicate by Routes.
        return self.routes is not None or self.nodes[key]["kind"] in ("parameter","incoming-parameter")

    def path(self,guards):
        from .review_inputs import _site
        _need(type(guards) is dict and guards.keys() in ({"gate","tests"},{"gate","tests","parameters"}))
        tests,self.gate = guards["tests"],guards["gate"]
        _need(type(tests) is list and len(tests)<=8 and type(self.gate) is str
              and len(self.gate)==1<<len(tests) and all(v in "01" for v in self.gate))
        for test in tests:
            required = {"op","node","size","site"}
            _need(type(test) is dict and (test.keys()==required or self.routes and self.routes.joined
                                          and test.keys() in (required|{"pattern"},required|{"lookup"})))
            key,n,op = test["node"],test["size"],test["op"]
            _need(type(key) is int and 0<=key<len(self.nodes) and type(n) is int
                  and (op in ("eq","starts","contains","ends") and 1<=n<=16
                       or op=="eq" and n==0 and getattr(self,"joint",False)
                       or op=="flag" and n==0 and getattr(self,"flags",False) and self.routes and self.routes.joined
                       or op in ("length-eq","length-min") and 0<=n<=16+int(op=="length-min"))
                  and _site(test["site"]) and self.valid_operand(len(self.guards),key))
            self.guards.append((key,self.width,self.width+n))
            self.width += n+1+int(op in ("eq","starts","length-eq"))
            _need(self.width<=64)
        if "parameters" in guards:
            keys = guards["parameters"]
            local = tests[:getattr(self,"first",len(tests))]
            _need(type(keys) is list and len(keys)<=len(local) and all(type(k) is int for k in keys)
                  and keys==list(dict.fromkeys(test["node"] for test in local)))
            self.guard_parameters = keys

    def origins(self,code,roots,positions):
        masks = {}
        for key,refs in code.items():
            bits = positions.get(key,0)
            for ref in refs:
                bits |= masks[ref]
            masks[key] = bits
        if self.guard_parameters is not None:
            self.spend(len(code))
            def union(keys):
                result = 0
                for key in keys:
                    result |= masks[key]
                return result
            self.data_masks.append(union(roots))
            self.guard_masks.append(union(self.guard_parameters))
        return masks

    def evidence(self):
        if not self.data_masks:
            return {}
        return dict(dataMasks=self.data_masks,guardMasks=self.guard_masks)

    def allowed(self,values):
        row = 0
        for i,(key,start,yes) in enumerate(self.guards):
            end = values[key][start]
            _need(end.bit_count()==1)
            if end==1<<yes:
                row |= 1<<i
        return self.gate[row]=="1"

    def spend(self,n=1):
        self.remaining -= n
        _limit(self.remaining>=0)

    def free(self):
        if self.relation is None:
            rows = [1<<k for k in range(self.width)]
            for action in self.generators:
                for k,next_state in enumerate(action):
                    rows[k] |= 1<<next_state
            for k in range(self.width):
                for i,bits in enumerate(rows):
                    if bits & (1<<k):
                        rows[i] |= rows[k]
            self.relation = tuple(rows)
        return self.relation

    def monoid(self):
        if self.classes is None:
            identity = tuple(range(self.width))
            seen,order = {identity},[identity]
            for item in order:
                self.spend(self.width*len(self.generators))
                for action in self.generators:
                    result = tuple(action[k] for k in item)
                    if result not in seen:
                        _limit(len(order)<_CLASSES)
                        seen.add(result)
                        order.append(result)
            self.classes = [tuple(1<<k for k in row) for row in order]
        return self.classes

    def advance(self,states,action):
        self.spend(states.bit_count())
        result = 0
        for k in _bits(states):
            result |= action[k]
        return result

    def forms(self,binding,roots):
        """Bind each incoming argument tuple as a unit before counting uses."""
        code = {}
        reached = set()
        def visit(i):
            self.spend()
            if i in code:
                return
            node = self.nodes[i]
            kind,edges = node.get("kind"),node.get("edges",[])
            if kind=="incoming-parameter":
                chosen = incoming(edges,binding)
                if self.routes:
                    reached.add(chosen["invocation"])
                refs = (chosen["to"],)
            elif kind in ("read","alternatives") and len(edges)>1 and self.routes and self.routes.joined:
                refs = tuple(e["to"] for e in edges)
            elif kind=="literal":
                _need(not edges and (node.get("literalKind")=="string"
                                     or getattr(self,"flags",False) and node.get("literalKind")=="boolean"))
                refs = ()
            elif kind=="predicate-value":
                _need(getattr(self,"flags",False) and self.routes and self.routes.joined and 1<=len(edges)<=8)
                refs = tuple(edge["to"] for edge in edges)
            elif kind in ("text-join","text-compose"):
                _need(len(edges)<=32)
                refs = tuple(edge["to"] for edge in edges)
            elif kind=="parameter":
                _need(not edges and node.get("open") is True)
                refs = ()
            else:
                _need(kind=="plus" and len(edges)==2 or kind in _COPY and len(edges)==1)
                refs = tuple(e["to"] for e in edges)
            for child in refs:
                visit(child)
            code[i] = refs

        uses = {}
        def use(i,times):
            uses[i] = min(2,uses.get(i,0)+times)
        for i in roots:
            visit(i)
            use(i,1)
        if self.guard_parameters is not None:
            self.data_keys = frozenset(code)
            if self.routes:
                self.routes.select(self,reached,visit,binding)
            for key in self.guard_parameters:
                if key not in self.data_keys:
                    visit(key)
                    # One predicate needs a deterministic value even when the
                    # observation never reads this input.
                    use(key,1)
            if self.inputs:
                self.origins(code,roots,self.inputs.positions)
        for key,_,_ in self.guards:
            _need(key in code)
            use(key,1)
        if self.inputs:
            self.inputs.begin(code)
            self.pinned = self.inputs.fixed
            for key in self.pinned:
                use(key,1)
        repeated = []
        for i in reversed(code):
            if self.nodes[i]["kind"]=="parameter" and uses[i]>1:
                repeated.append(i)
            for child in code[i]:
                use(child,uses[i])
        return code,tuple(repeated)

    def variants(self,code,repeated):
        choices = self.monoid() if repeated else ()
        size = len(choices)**len(repeated) if repeated else 1
        _limit(self.count+size<=_ROWS)
        self.spend(size*len(code))
        self.count += size
        for variant in product(choices,repeat=len(repeated)):
            yield dict(zip(repeated,variant,strict=True)),0

    def compose(self,values,code,width):
        for key,refs in code.items():
            if not refs:
                if key in self.fixed:
                    values[key] = self.fixed[key][:width]
                elif self.nodes[key]["kind"] in ("text-join","text-compose"):
                    values[key] = tuple(1<<i for i in range(width))
                elif key not in values:
                    values[key] = self.free()[:width]
            else:
                states = values[refs[0]]
                for ref in refs[1:]:
                    right = values[ref]
                    states = tuple(self.advance(row,right) for row in states)
                values[key] = states

    def outcome(self,roots,code,repeated):
        variants = None
        if (self.guards or self.pinned) and self.project:
            from .word_projection import plan
            variants = plan(self,roots,code,repeated)
        direct = variants is not None
        width = self.output if direct else self.width
        if not direct:
            variants = self.variants(code,repeated)
        ends = 0
        for values,tag in variants:
            self.compose(values,code,width)
            if self.guards and not direct and not self.allowed(values):
                continue
            self.feasible += 1
            states = 1<<self.initial
            for root in roots:
                states = self.advance(states,values[root])
            if self.inputs:
                self.spend(len(self.pinned)+1)
                self.inputs.observe(values,tag,states)
            ends |= states
        if self.inputs:
            self.inputs.finish(self.final)
        if not ends and self.guards:
            return "unreachable"
        _need(ends)
        return "never" if not ends & self.final else "mixed" if ends & ~self.final else "always"


def solve(nodes,roots,proof,*,guards=None,project=True,entry=None):
    model = _Effects(nodes,proof,guards=guards,project=project,entry=entry)
    outcomes,repeats = [],[]
    for code,repeated in vectors(model,roots,"word effects"):
        outcomes.append(model.outcome(roots,code,repeated))
        repeats.append(len(repeated))
    if not model.feasible:
        raise Unsupported("no caller tuple reaches the text observation")
    if model.routes:
        model.routes.complete()
    extra = {} if guards is None else dict(feasible=model.feasible,guardTests=len(model.all_guards))
    if model.inputs:
        extra.update(model.inputs.summary())
    if model.projected:
        extra["projectedStates"] = model.projected
    return dict(**extra,**model.evidence(),outcomes=outcomes,repeated=repeats,callerCases=len(outcomes),
                combinations=model.count,transformations=max(model.max_maps,len(model.classes or ())))
