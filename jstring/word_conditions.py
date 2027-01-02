"""Local acyclic branch conditions for a selected text observation."""
from types import SimpleNamespace

from .argument_sources import _at
from .decision_errors import Exhausted, Unsupported
from .handle_guards import _unwrap
from .name_checks import _ECMA
from .predicates import parts

NOTE = ("local paths to a standalone observation, immutable text parameters, "
        "ordinary total text tests, no caller path or implicit exceptions")
PARAMETERS = ("condition-only text formals follow the same incoming arguments as output values, "
              "masks report structural origins before path filtering")
_MAX = 8
_ALL = (1<<(1<<_MAX))-1
_MASKS = tuple(sum(1<<r for r in range(1<<_MAX) if r & (1<<i)) for i in range(_MAX))
_JS = {b"includes":"contains",b"startsWith":"starts",b"endsWith":"ends"}
_METHODS = {**dict.fromkeys(_ECMA,_JS),
            "java":{b"contains":"contains",b"startsWith":"starts",b"endsWith":"ends",b"equals":"eq"},
            "python":{b"startswith":"starts",b"endswith":"ends"},
            "go":{b"Contains":"contains",b"HasPrefix":"starts",b"HasSuffix":"ends"}}


def _need(ok):
    if not ok:
        raise Unsupported("expected a local path guarded by plain text predicates")


def _literal(node,allow_empty=False):
    _need(node.type in {"string","string_literal","interpreted_string_literal"})
    raw = node.text
    _need(len(raw)>=(2 if allow_empty else 3) and raw[:1] in (b"'",b'"') and raw[:1]==raw[-1:] and raw[:1] not in raw[1:-1]
          and not any(c in raw for c in (b"\\",b"\0",b"\n",b"\r")))
    value = raw[1:-1].decode()
    if len(value)>16:
        raise Exhausted("text predicate length limit exceeded")
    return value


class _Paths:
    joint = linked = in_helper = False

    def __init__(self,query,file,unit):
        self.query,self.file,self.unit = query,file,unit
        self.tests,self.patterns = [],[]
        self.go_checked = None
        self.slots = None

    def atom(self,node,op,ident,pattern):
        ident,pattern = _unwrap(ident),_unwrap(pattern)
        if self.linked and self.query.contract.get("joins")=="paths":
            from .word_patterns import atom
            return atom(self,node,op,ident,pattern)
        if op=="eq" and pattern.type=="identifier":
            ident,pattern = pattern,ident
        value = _literal(pattern,self.joint and op=="eq")
        return self.record(node,op,ident,value,len(value))

    def record(self,node,op,ident,value,size):
        if len(self.tests)>=_MAX:
            raise Exhausted("text predicate count exceeded")
        ident = _unwrap(ident)
        binding = self.unit.bindings
        formal = op!="flag" and not self.in_helper and ident.type=="identifier" and binding.unchanged_parameter(ident)
        _need(formal or self.linked and self.slots is not None)
        slot = binding.declaration(ident) if formal else None
        if not formal:
            from .word_templates import candidate
            # Keep the read at this predicate. An assignment made after the
            # test must never redirect it to a later value of the same name.
            _need(ident.type in ("identifier","binary_operator","binary_expression",
                                 "call","call_expression","method_invocation")
                  or op=="flag" and ident.type in ("true","false")
                  or getattr(self.query,"templates",False) and candidate(ident,self.unit.lang)
                  or self.linked and self.query.contract.get("joins")=="paths"
                  and ident.type in ("conditional_expression","ternary_expression"))
            key = self.slots.setdefault(ident,len(self.slots))
        elif self.slots is None:
            declaration = _at(self.file,slot)
            matches = [n["id"] for n in self.query.nodes if n["kind"] in {"parameter","incoming-parameter"}
                       and n["site"]==declaration]
            _need(len(matches)==1)
            key = matches[0]
        else:
            from .argument_language import _slot
            _slot(slot,self.unit.lang)
            key = self.slots.setdefault(slot,len(self.slots))
        mask = _MASKS[len(self.tests)]
        self.tests.append(dict(op=op,node=key,size=size,site=_at(self.file,node)))
        self.patterns.append(value)
        return mask

    def method(self,node):
        from .accumulator_origins import _member
        lang = self.unit.lang
        receiver,key,args = _member(node,lang)
        op = _METHODS[lang].get(key)
        _need(op)
        if lang=="go":
            from .go_builders import _imports
            _need(receiver.type=="identifier" and not self.unit.bindings.declaration(receiver)
                  and len(args)==2 and len(receiver.text)<=128)
            if self.go_checked is None:
                self.go_checked = receiver.text.decode()
                ref = SimpleNamespace(file=self.file,callers=self.query.callers,spend=self.query.spend)
                _imports(ref,self.unit.node.parent,self.go_checked)
            _need(receiver.text.decode()==self.go_checked)
            return self.atom(node,op,*args)
        _need(len(args)==1)
        return self.atom(node,op,receiver,args[0])

    def test(self,node,depth=0):
        self.query.spend()
        if depth>16:
            raise Exhausted("text predicate nesting limit exceeded")
        node = _unwrap(node)
        if self.linked and getattr(self.query,"flags",False) and node.type in ("identifier","true","false"):
            return self.record(node,"flag",node,"",0)
        if node.type in ("call","call_expression","method_invocation"):
            if self.linked and getattr(self.query,"flags",False):
                from .word_flags import computed
                if not computed(node,self.unit.lang):
                    return self.record(node,"flag",node,"",0)
            return self.method(node)
        chunks = parts(node)
        if node.type in ("unary_expression","not_operator"):
            _need(len(chunks)==2 and chunks[0].type in ("!","not"))
            return _ALL ^ self.test(chunks[1],depth+1)
        _need(node.type in ("binary_expression","comparison_operator","boolean_operator")
              and len(chunks)==3)
        left,symbol,right = chunks
        op = symbol.type
        lang = self.unit.lang
        if op in ("and","&&","or","||"):
            a,b = self.test(left,depth+1),self.test(right,depth+1)
            return a & b if op in ("and","&&") else a | b
        if self.linked and getattr(self.query,"flags",False) and (
                op in (("===","!==") if lang in _ECMA else ("==","!="))
                or lang=="python" and op in ("is","is not")):
            for literal,expr in ((right,left),(left,right)):
                token = _unwrap(literal).type
                if token in ("true","false"):
                    truth = self.test(expr,depth+1)
                    return truth if (token=="true")==(op in ("==","===","is")) else _ALL ^ truth
        if op in ("in","not in") and lang=="python":
            answer = self.atom(node,"contains",right,left)
            return answer if op=="in" else _ALL ^ answer
        _need((lang in _ECMA and op in ("===","!==")) or
              (lang in ("python","go") and op in ("==","!=")))
        answer = self.atom(node,"eq",left,right)
        return answer if op.startswith("=") else _ALL ^ answer

    def reach(self,call):
        ir = self.unit.ir
        _need(self.unit.lang in _METHODS and not ir.reasons and not self.unit.node.has_error)
        if len(ir.blocks)>256 or len(ir.edges)>1024:
            raise Exhausted("text observation block limit exceeded")
        goals = ir.selected(call)
        _need(len(goals)==1 and len(ir.code[goals[0]])==1)
        goal = goals[0]
        ins = ir.code[goal][0]
        _need(not ins.conditional and ins.action.kind=="expr" and ins.action.value==call)
        active,results = set(),{}
        def visit(k):
            self.query.spend()
            _need(k not in active)
            if k in results:
                return results[k]
            active.add(k)
            kind,edges = ir.blocks[k]["kind"],ir.succ[k]
            if kind in ("return","exit"):
                mask = 0
            elif kind in ("entry","statement"):
                _need(len(edges)==1 and edges[0][1]=="next")
                after = visit(edges[0][0])
                mask = _ALL if k==goal else after
            elif kind=="branch":
                _need(len(edges)==2 and {t for _,t in edges}=={"true","false"} and len(ir.code[k])==1)
                choices = {arm:visit(child) for child,arm in edges}
                if choices["true"]==choices["false"]:
                    mask = choices["true"]
                else:
                    test = ir.code[k][0].action
                    _need(test.kind=="test" and test.value and test.value.end_byte<=call.start_byte)
                    enabled = self.test(test.value)
                    mask = (choices["true"] & enabled) | (choices["false"] & (_ALL ^ enabled))
            else:
                raise Unsupported("expected an acyclic local text observation")
            active.remove(k)
            results[k] = mask
            return mask
        mask = visit(0)
        _need(mask and goal in results)
        return dict(tests=self.tests,gate="".join("1" if mask & (1<<i) else "0"
                                               for i in range(1<<len(self.tests))))


def _advance(op,word,i,c):
    """State i records the matching prefix length. Equality and prefix have a dead state."""
    if op=="flag":
        return 0
    n = len(word)
    if op in ("eq","starts"):
        if i==n and op=="starts":
            return n
        return i+1 if i<n and word[i]==c else n+1
    if op=="contains" and i==n:
        return n
    if c is None:
        return 0
    tail = word[:i]+c
    for length in range(min(n,len(tail)),0,-1):
        if tail.endswith(word[:length]):
            return length
    return 0


def extend(query,file,unit,call,options):
    """Make one disjoint union of the observer and all local predicate automata."""
    paths,proof = read_paths(query,file,unit,call,options)
    return combined(options,proof,paths.patterns,unit.lang)


def trace_with_guards(query,file,unit,args,contract):
    """Visit all roots in one segment. A second trace could mix different callers."""
    paths = local_paths(query,file,unit,contract)
    paths.slots = {}
    proof = paths.reach(args[0].parent.parent)
    roots,_ = query.trace_roots((*args,*paths.slots),True)
    keys = list(roots[len(args):])
    for test in proof["tests"]:
        test["node"] = keys[test["node"]]
    proof["parameters"] = keys
    query.prepared_path = paths,proof
    return roots[:len(args)]


def read_paths(query,file,unit,call,options):
    if "guardInputs" in options:
        return query.prepared_path
    paths = local_paths(query,file,unit,options)
    return paths,paths.reach(call) if "conditions" in options else dict(gate="1",tests=[])


def evidence(contract,extra,notes):
    if "guardInputs" in contract or contract.get("conditions")=="linked":
        extra.update(guardInputs="parameters")
        notes.append(PARAMETERS)


def proof_roots(f,roots):
    """Keep condition roots separate from the byte-checked observed arguments."""
    guards = f.get("guards")
    has = type(guards) is dict and "parameters" in guards
    masks = ("dataMasks","guardMasks")
    if "guardInputs" not in f:
        if has or PARAMETERS in f["assumptions"] or any(k in f for k in masks):
            return None
        return roots
    if (not has or f["guardInputs"]!="parameters" or PARAMETERS not in f["assumptions"]
            or f.get("conditions") not in ("local","lengths","linked")):
        return None
    keys = guards["parameters"]
    if (type(keys) is not list or len(keys)>_MAX
            or any(type(k) is not int or not 0<=k<len(f["nodes"]) for k in keys)
            or len(set(keys))!=len(keys)):
        return None
    for name in masks:
        if "entry" in f or f.get("inputs")=="open":
            maximum = (1<<32)-1 if f.get("inputs")=="open" else 255
            if (type(f.get(name)) is not list or len(f[name])!=f.get("callerCases")
                    or any(type(v) is not int or not 0<=v<=maximum for v in f[name])):
                return None
        elif name in f:
            return None
    return roots+keys


def local_paths(query,file,unit,options):
    if options.get("conditions") in ("lengths","linked"):
        from .word_lengths import LengthPaths
        paths = LengthPaths(query,file,unit)
    else:
        paths = _Paths(query,file,unit)
    paths.joint = options.get("identity")=="joint"
    paths.linked = options.get("conditions")=="linked"
    return paths


def combined(options,proof,patterns,lang=None):
    """Use disjoint state ranges for independent tests on the same input values."""
    extra = "".join(p for p in patterns if p is not None)
    alphabet = "".join(dict.fromkeys(options["alphabet"]+extra))
    more = len(alphabet)-len(options["alphabet"])
    defaults = 1
    if None in patterns:
        from .word_lengths import COLUMNS,UNITS,width as size
        unit = UNITS[lang]
        options = dict(options,_lengthUnit=unit)
        defaults = COLUMNS[unit]
        weights = [size(c,unit) for c in alphabet]+list(range(1,defaults+1))
    table = [row+[row[-1]]*(more+defaults-1) for row in options["transitions"]]
    for test,word in zip(proof["tests"],patterns,strict=True):
        offset = len(table)
        op = test["op"]
        width = test["size"]+1+int(op in ("eq","starts","length-eq"))
        if offset+width>64 or len(alphabet)+defaults>65:
            raise Exhausted("combined text predicate state limit exceeded")
        for i in range(width):
            if word is None:
                table.append([offset+min(i+n,width-1) for n in weights])
            else:
                table.append([offset+_advance(op,word,i,c) for c in (*alphabet,*([None]*defaults))])
    return dict(options,alphabet=alphabet,transitions=table),proof
