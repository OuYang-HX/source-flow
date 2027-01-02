"""Bind each ambiguous text read to its last write on a predicate row."""
from .arguments import _at
from .control_prefix import prefix
from .decision_errors import Exhausted, Unsupported


NOTE = ("replay each acyclic prefix and choose the last reaching write at each read, "
        "same branch assignment for all operands in a caller")


def need(ok):
    if not ok:
        raise Unsupported("incomplete branch assignment evidence")


def _bits(mask,n):
    return "".join("1" if mask & (1<<i) else "0" for i in range(n))


def _reach(steps,width):
    active = [0]*len(steps)
    all_rows = (1<<width)-1
    active[0] = all_rows
    for i,step in enumerate(steps):
        targets = step["next"]
        need(type(targets) is list and type(step) is dict)
        if i==len(steps)-1:
            need(targets==[] and "test" not in step)
        elif "test" in step:
            truth = step["test"]
            need(type(truth) is str and len(truth)==width and not set(truth)-{"1","0"}
                 and len(targets)==2 and targets[0]!=targets[1])
            yes = int(truth[::-1],2)
            split = (yes,all_rows^yes)
        else:
            need(len(targets)==1 and targets[0] is not None)
            split = (all_rows,)
        for j,dest in enumerate(targets):
            if dest is None:
                continue
            need(type(dest) is int and i<dest<len(steps))
            selected = active[i] & split[j]
            need(not selected & active[dest])
            active[dest] |= selected
    return active


class Prefix:
    def __init__(self,paths,call,roots):
        from .word_alternatives import add, relevant
        unit = paths.unit
        ir = unit.ir
        root,order = prefix(unit,call,handles_choices=True)
        need(root==call and ir.code[order[-1]][0].action.kind=="expr")
        self.order = {b:i for i,b in enumerate(order)}
        self.reads = []
        self.inline,self.helpers,self.returns = {},[],{}
        expressions = relevant(paths.query,unit,roots,order)
        self.steps = []
        for b in order:
            paths.query.spend()
            code,kind = ir.code[b],ir.blocks[b]["kind"]
            head = call if b==order[-1] else unit.node if b==0 else ir.nodes[b]
            step = dict(site=_at(paths.file,head),next=[])
            self.steps.append(step)
            add(self,paths,expressions.get(b,()),self.order[b])
            if b==order[-1]:
                continue
            ends = {arm:self.order.get(dst) for dst,arm in ir.succ[b]}
            if kind=="branch":
                need(ends.keys()=={"true","false"} and len(code)==1 and code[0].action.kind=="test")
                step["test"] = paths.test(code[0].action.value)
                step["next"] = [ends["true"],ends["false"]]
            else:
                need(kind in ("entry","statement") and ends.keys()=={"next"}
                     and all(not c.conditional for c in code))
                step["next"] = [ends["next"]]
        width = 1<<len(paths.tests)
        for step in (*self.steps,*self.inline.values()):
            if "test" in step:
                step["test"] = _bits(step["test"],width)
        mask = _reach(self.steps,width)[-1]
        need(mask)
        self.stage = dict(tests=paths.tests,gate=_bits(mask,width))
        self.program = dict(steps=self.steps,reads=self.reads)
        if self.inline:
            self.program["expressions"] = list(self.inline.values())

    def record(self,query,node,refs):
        reaching = query.unit.reaching
        use = reaching.uses[query.local.index[node][0]]
        blocks = [reaching.defs[d]["block"] for d in use["definitions"]]
        need(len(blocks)==len(refs) and all(b in self.order for b in [*blocks,use["block"]]))
        item = dict(node=query.ids[node],at=self.order[use["block"]],definitions=[self.order[b] for b in blocks])
        self.reads.append(item)
        if len(self.reads)>32:
            raise Exhausted("joined text read limit exceeded")


def _inside(outer,inner):
    from .review_inputs import _site
    return (_site(inner) and outer["file"]==inner["file"]
            and outer["byteOffset"]["start"]<=inner["byteOffset"]["start"]
            and inner["byteOffset"]["end"]<=outer["byteOffset"]["end"])


def verify(stage,nodes,tests):
    """Rebuild choice tables from the acyclic program, never from reported counts."""
    from .review_inputs import _member
    program = stage["flow"]
    steps,reads = program["steps"],program["reads"]
    gate,owner = stage["gate"],stage["owner"]
    need(type(steps) is list and 2<=len(steps)<=256 and type(reads) is list and len(reads)<=32
         and steps[0]["site"]==owner and steps[-1]["site"]==stage["call"]
         and all(_member(owner,step["site"]) for step in steps[1:]))
    active = _reach(steps,len(gate))
    need(gate==_bits(active[-1],len(gate)))
    # The bit for a condition can depend only on writes and tests before
    # that branch. Later tests cannot affect its activation.
    activations = []
    def register(pc,part):
        first = len(activations)
        # A nested conditional can lie inside this test's source span but
        # own a separate set of predicate bits. Older disjoint receipts
        # relied solely on containment.
        count = part.get("count")
        if "count" in part:
            need(type(count) is int and 1<=count<=len(tests)-first and "at" in part)
        limit = len(tests) if count is None else first+count
        while len(activations)<limit and _inside(part["site"],tests[len(activations)]["site"]):
            activations.append(active[pc])
        end = len(activations)
        need(end>first and (count is None or end==limit))
        mask = ((1<<end)-1)^((1<<first)-1)
        truth = part["test"]
        need(type(truth) is str and len(truth)==len(gate) and not set(truth)-{"0","1"}
             and all(c==truth[i & mask] for i,c in enumerate(truth)))
    choices = {}
    from .word_alternatives import verify as inline
    expressions = program.get("expressions",[])
    need(type(expressions) is list and len(expressions)<=8)
    pending = list(reversed(expressions))
    for pc,step in enumerate(steps):
        while pending and pending[-1]["at"]==pc:
            part = pending.pop()
            need(type(part["at"]) is int and pc>0)
            k = inline(part,step,nodes,_inside)
            need(k not in choices)
            register(pc,part)
            choices[k] = tuple(int(c=="0") if active[pc] & (1<<i) else None for i,c in enumerate(part["test"]))
        if "test" in step:
            register(pc,step)
    need(not pending)
    helpers = program.get("helpers",[])
    need(type(helpers) is list and len(helpers)<=8)
    owners = {}
    if helpers:
        from .word_helper_choices import verify as check_helpers
        owners = check_helpers(stage,nodes,helpers,tests,active,activations,choices)
    need(len(activations)==len(tests))
    for read in reads:
        slot,pc,defs = read["node"],read["at"],read["definitions"]
        need(type(slot) is int and 0<=slot<len(nodes) and slot not in choices
             and type(pc) is int and 0<pc<len(steps) and type(defs) is list
             and 2<=len(defs)<=32 and all(type(d) is int and 0<=d<pc for d in defs)
             and len(set(defs))==len(defs))
        row = nodes[slot]
        need(row["kind"]=="read" and "frame" not in row and len(defs)==len(row["edges"])
             and _inside(steps[pc]["site"],row["site"]))
        assignment = [None]*len(gate)
        for d,j in sorted((d,j) for j,d in enumerate(defs)):
            edge = row["edges"][j]
            if d:
                need(_inside(steps[d]["site"],edge["definition"]) and "test" not in steps[d])
            else:
                origin = nodes[edge["to"]]
                need("definition" not in edge and origin["kind"] in ("incoming-parameter","parameter")
                     and _member(owner,origin["site"]))
            bits = active[pc] & active[d]
            while bits:
                bit = bits & -bits
                assignment[bit.bit_length()-1] = j
                bits ^= bit
        need(all(v is not None or not active[pc] & (1<<i) for i,v in enumerate(assignment)))
        choices[slot] = tuple(assignment)
    return choices,activations,owners
