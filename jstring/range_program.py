"""Exact affine integer transfer within a bounded, single-input branch program."""
from .decision_errors import Exhausted, Unsupported
from .loop_intervals import _at, _partition, _sub
from .loops import _COMPARE

LOW,HIGH = -(1<<31),(1<<31)-1


def need(ok,reason="unconfirmed integer flow"):
    if not ok:
        raise Unsupported(reason)


def limit(ok):
    if not ok:
        raise Exhausted("interval program budget exceeded")


def integer(n):
    return type(n) is int and LOW<=n<=HIGH


def merge(states):
    """A disjoint interval cover. Equal states on touching pieces may coalesce."""
    merged = []
    for lo,hi,env in sorted(states,key=lambda row:row[0]):
        need(lo<=hi and (not merged or merged[-1][1]<lo))
        if merged and merged[-1][1]+1==lo and merged[-1][2]==env:
            merged[-1] = merged[-1][0],hi,env
        else:
            merged.append((lo,hi,env))
            limit(len(merged)<=256)
    return merged


class Machine:
    def __init__(self,contract,lang=None):
        self.contract = contract
        self.lang = lang
        self.finite = contract.get("arithmetic")=="finite"
        self.work = 16384
        self.series = {}
        self.visits = 0
        self.reached = []
        self.next_arity = None

    def inputs(self):
        lo,hi = self.contract["minParameter"],self.contract["maxParameter"]
        if self.finite:
            limit(hi-lo<256)
            return [(x,x,((0,x),)+(None,)*31) for x in range(lo,hi+1)]
        return [(lo,hi,((1,0),)+(None,)*31)]

    def quotient(self,op,left,right):
        need(right!=0,"reachable zero divisor in integer arithmetic")
        if self.lang=="python":
            need(op in ("%","//"),"floating division is outside the integer model")
            return left%right if op=="%" else left//right
        need(op in ("/","%"))
        if self.lang in ("javascript","typescript","tsx","arkts"):
            need(op=="%" or left%right==0,"non-integral Number division")
        else:
            need(self.lang in ("java","c","cpp","go","rust","sql"),"unknown integer division model")
            need((left,right)!=(LOW,-1),"signed division overflow")
        q = abs(left)//abs(right)
        if (left<0)!=(right<0):
            q = -q
        return left-q*right if op=="%" else q

    def charge(self,depth):
        self.work -= 1
        limit(self.work>=0 and depth<=48)

    def term(self,expr,state,depth=0):
        self.charge(depth)
        lo,hi,env = state
        need(type(expr) is list and len(expr) in (2,3))
        op = expr[0]
        if op=="int":
            need(len(expr)==2 and integer(expr[1]))
            return 0,expr[1]
        if op=="read":
            i = expr[1]
            need(len(expr)==2 and type(i) is int and 0<=i<len(env) and env[i] is not None,
                 "missing integer definition on a reachable branch")
            return env[i]
        a,b = self.term(expr[1],state,depth+1)
        if op=="neg":
            need(len(expr)==2)
            form = -a,-b
        else:
            need(len(expr)==3 and (op in ("+","-","*") or self.finite and op in ("/","//","%")))
            c,d = self.term(expr[2],state,depth+1)
            if op=="+":
                form = a+c,b+d
            elif op=="-":
                form = a-c,b-d
            elif op in ("/","//","%"):
                need(a==c==0)
                form = 0,self.quotient(op,b,d)
            elif not (a and c):
                form = a*d+c*b,b*d
            elif lo==hi:
                form = 0,(a*lo+b)*(c*lo+d)
            else:
                raise Unsupported("non-affine product over multiple inputs")
        need(integer(_at(form,lo)) and integer(_at(form,hi)),"intermediate outside signed int32")
        limit(all(abs(k)<1<<53 for k in form))
        return form

    def argument(self,arg,state,selected):
        if selected and self.contract["selection"]=="divisor":
            need(type(arg) is list and len(arg)==3 and arg[0]=="divisor")
            self.term(arg[1],state)
            return self.term(arg[2],state)
        return self.term(arg,state)

    def split(self,expr,states,depth=0):
        self.charge(depth)
        need(type(expr) is list and len(expr) in (2,3))
        op = expr[0]
        if op=="not":
            need(len(expr)==2)
            yes,no = self.split(expr[1],states,depth+1)
            return no,yes
        need(len(expr)==3)
        if op=="with":
            code = expr[1]
            need(type(code) is list and code and all(step["op"]=="invoke" for step in code))
            return self.split(expr[2],self.run(code,states,depth+1),depth+1)
        if op in ("and","or"):
            yes,no = self.split(expr[1],states,depth+1)
            if op=="and":
                hit,miss = self.split(expr[2],yes,depth+1)
                return hit,merge(no+miss)
            hit,miss = self.split(expr[2],no,depth+1)
            return merge(yes+hit),miss
        need(type(op) is str and op in _COMPARE)
        yes,no = [],[]
        for state in states:
            lo,hi,env = state
            diff = _sub(self.term(expr[1],state),self.term(expr[2],state))
            for a,b in _partition(lo,hi,[diff]):
                (yes if _COMPARE[op](_at(diff,a),0) else no).append((a,b,env))
        return merge(yes),merge(no)

    def invoke(self,step,states,depth):
        need(self.contract.get("helpers") in ("locals","snapshot"))
        args,dest = step["arguments"],step["slot"]
        need(type(args) is list and 1<=len(args)<=8 and type(dest) is int and 0<=dest<32)
        changed = []
        for state in states:
            lo,hi,env = state
            need(env[dest] is None,"helper temporary is already bound")
            frame = tuple(self.term(a,state) for a in args)+(None,)*(32-len(args))
            returned = []
            residual = self.run(step["body"],[(lo,hi,frame)],depth+1,returned)
            need(not residual,"a reachable helper path falls through")
            cursor = lo
            for a,b,result in merge(returned):
                need(a==cursor and b<=hi,"incomplete helper return partition")
                changed.append((a,b,env[:dest]+(result,)+env[dest+1:]))
                cursor = b+1
            need(cursor==hi+1,"incomplete helper return partition")
        return merge(changed)

    def observation(self,values,index,arrival):
        if self.next_arity is not None:
            return values+(None,)*(32-len(values))
        return (0,1) if arrival else values[index]

    def truth(self,test,states):
        yes,no = self.split(test,states)
        self.reached.extend((a,b,(0,1)) for a,b,_ in yes)
        self.reached.extend((a,b,(0,0)) for a,b,_ in no)

    def run(self,code,states,depth=0,returns=None,control=None):
        limit(depth<=48)
        need(type(code) is list)
        for step in code:
            self.charge(depth)
            need(type(step) is dict)
            op = step["op"]
            if op=="if":
                yes,no = self.split(step["test"],states)
                states = merge(self.run(step["then"],yes,depth+1,returns,control)
                               +self.run(step["else"],no,depth+1,returns,control))
            elif op=="switch":
                from .switch_program import execute
                states = execute(self,step,states,depth,returns)
            elif op=="while":
                from .range_loops import repeat
                states = repeat(self,step,states,depth,returns)
            elif op in ("break","continue"):
                need(control is not None,"loop transfer outside a loop")
                control[int(op=="continue")].extend(states)
                return []
            elif op=="invoke":
                states = self.invoke(step,states,depth)
            elif op=="return":
                need(returns is not None)
                for state in states:
                    returns.append((*state[:2],self.term(step["value"],state)))
                return []
            elif op=="exit":
                need(returns is None)
                if "value" in step:
                    for state in states:
                        self.term(step["value"],state)
                return []
            elif op=="visit":
                from .range_visits import record
                need(control is not None and returns is None and self.next_arity is None)
                record(self,step,states,depth)
            elif op=="observe":
                need(returns is None)
                args = step["arguments"]
                i = self.contract["argument"]
                arrival = self.next_arity is None and self.contract["selection"]=="arrival"
                need(type(args) is list and (0 if arrival else 1)<=len(args)<=16)
                if self.next_arity is None and self.contract["selection"]=="condition":
                    need(len(args)==1 and type(args[0]) is list and len(args[0])==2 and args[0][0]=="truth")
                    self.truth(args[0][1],states)
                    return []
                if self.next_arity is not None:
                    need(len(args)==self.next_arity,"callee arity mismatch")
                else:
                    need(arrival or i<len(args),"missing selected argument")
                for state in states:
                    values = tuple(self.argument(arg,state,self.next_arity is None and j==i)
                                   for j,arg in enumerate(args))
                    result = self.observation(values,i,arrival)
                    self.reached.append((*state[:2],result))
                return []
            else:
                need(op=="set" and type(step["slot"]) is int and 0<=step["slot"]<32)
                dest = step["slot"]
                changed = []
                for state in states:
                    env = list(state[2])
                    env[dest] = self.term(step["value"],state)
                    changed.append((*state[:2],tuple(env)))
                states = merge(changed)
        return states

    def parts(self,program,frames=()):
        if frames and not frames[0]["parameters"]:
            need(self.contract.get("callers")=="snapshot","expected a parameterized entry")
            need((self.contract.get("property")!="differs" or self.contract.get("basis")=="return") and
                 (self.contract.get("selection")!="formula" or self.contract.get("scale")==0),
                 "the expected expression needs an entry parameter")
            # A parameterless entry has one execution. Slot zero starts empty.
            states = [(0,0,(None,)*32)]
        else:
            states = self.inputs()
        for frame in frames:
            self.next_arity = frame["expected"]
            self.reached = []
            self.run(frame["program"],states)
            states = merge(self.reached)
        self.next_arity = None
        self.reached = []
        self.run(program,states)
        return merge(self.reached)

    def solve(self,program):
        parts = self.parts(program)
        if "observer" in self.contract:
            from .range_visits import summarize_visits
            need(not parts)
            return summarize_visits(self)
        return summarize(parts,self.contract)


def summarize(parts,contract):
    need(parts,"no input reaches the observation")
    reached = below = above = 0
    minimum,maximum = HIGH,LOW
    low,high = contract["minAllowed"],contract["maxAllowed"]
    pieces = []
    for a,b,(m,n) in parts:
        need(contract["minParameter"]<=a<=b<=contract["maxParameter"])
        x,y = m*a+n,m*b+n
        need(integer(x) and integer(y))
        minimum,maximum = min(minimum,x,y),max(maximum,x,y)
        reached += b-a+1
        pieces.append([a,b,m,n])
        for first,last in _partition(a,b,[(m,n-low),(m,n-high)]):
            v = first*m+n
            if v<low:
                below += last-first+1
            elif v>high:
                above += last-first+1
    return dict(reached=reached,below=below,above=above,minimum=minimum,maximum=maximum,
                comparison="present" if below or above else "absent",pieces=pieces)
