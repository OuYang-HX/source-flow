"""Project the prefix of one observation onto correlated zero/nonzero input rows."""
from . import boolean_domain, boolean_expression, handle_guards, handle_syntax
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, parameters
from .event_order import _Unknown
from .model import children
from .shape_schema import digest
from .structure import position


NOTES = ["ordinary integer parameters, classified by equality to zero",
         "parameter zero uses the low bit, with one for nonzero",
         "exclude a concern only across all reaching input classes"]
FLAGS = ["ordinary Boolean parameters, with no side effects in the tests",
         "parameter zero uses the low bit, with one for true", NOTES[-1]]


def _need(ok):
    if not ok:
        raise Unsupported("expected stable integer parameters and an ordinary branch prefix")


def _bound(ok):
    if not ok:
        raise Exhausted("conditional storage limit exceeded")


def _matches(row,tests,required):
    return all(bool(tests[abs(ref)-1]["taken"] & (1<<row))==(ref>0) for ref in required)


def _lists(form):
    return [_lists(x) for x in form] if type(form) is tuple else form


def _table(form,count):
    remaining = 512

    def unpack(value,depth=0):
        nonlocal remaining
        remaining -= 1
        _bound(remaining>=0 and depth<=64)
        if type(value) is list:
            _need(2<=len(value)<=3 and type(value[0]) is str
                  and value[0] in ("input","constant","not","and","or","eq","ne"))
            return tuple(unpack(x,depth+1) if type(x) is list else x for x in value)
        raise Unsupported("invalid branch formula")

    _,_,columns,full = boolean_domain._domain((False,)*count)
    answer = boolean_domain._evaluate(unpack(form),tuple(reversed(columns)),full)
    _need((answer.yes|answer.no)==full)
    return answer.yes


def _flag_body(ev,file,fn,lang):
    from types import SimpleNamespace
    from .ticket_returns import _header

    flow = SimpleNamespace(ev=ev)
    boolean_expression._context(flow,file,fn,lang)
    params = parameters(fn,lang)
    body,_ = _header(fn,lang,procedure=True)
    _need(tuple(boolean_expression._parameters(flow,file,fn,lang,True))==params)
    _need(all(p.text.isascii() for p in params))
    _bound(len(params)<=4)
    boolean_expression._validate_names(tuple(p.text.decode() for p in params),lang)
    rows = children(body)
    if lang=="go" and len(rows)==1 and rows[0].type=="statement_list":
        rows = children(rows[0])

    def classify(expr):
        return boolean_expression.parse_condition(flow,file,lang,expr,params)[0]

    return params,rows,classify


def _bare_return(stmt,lang):
    if lang=="rust" and stmt.type=="expression_statement":
        parts = children(stmt)
        if len(parts)!=1:
            return False
        stmt = parts[0]
    kind = "return_expression" if lang=="rust" else "return_statement"
    return stmt.type==kind and not children(stmt)


def _reaches(row,tests,guards,exits):
    return (_matches(row,tests,guards)
            and not any(_matches(row,tests,exit["guard"]) for exit in exits))


class Prefix:
    def __init__(self,fn,lang,stmt,mode,ev,file,forward=False,*,expressions=None):
        # A specialized statement reader may accept parameter reads after
        # checking its own targets and operands. The default rejects all uses.
        self.expressions = expressions
        self.forward, self.passed = forward, False
        self.lang = lang
        self.stmt = stmt
        self.classify = None
        if mode=="booleans":
            params,body,self.classify = _flag_body(ev,file,fn,lang)
        else:
            params,body,_ = handle_syntax.procedure(fn,lang,False)
        _need((params or expressions is not None) and len(params)==len({p.text for p in params}))
        _bound(len(params)<=4)
        self.params = tuple(p.text for p in params)
        if expressions is not None:
            expressions.start(self.params)
            if self.classify is None:
                self.classify = expressions.condition
        self.positions = [position(p) for p in params]
        self.tests = []
        self.steps = []
        self.guards = None
        self.exits = []
        self._scan(body,())
        _need(self.guards is not None and (self.tests or self.passed or expressions is not None))
        _bound(len(self.steps)*(1<<len(params))<=1024)
        # Reject ambiguous lexical spellings and declarations with hoisting
        # effects even when a suffix lies after the selected statement.
        pending = [fn.child_by_field_name("body")]
        while pending:
            node = pending.pop()
            if node.type=="identifier":
                _need(node.text.isascii() and b"\\" not in node.text)
            _need(node.type not in ("global_statement","nonlocal_statement","function_declaration",
                                    "function_definition","function_item","with_statement","yield",
                                    "yield_expression","await_expression","decorated_definition"))
            pending.extend(children(node))

    def _stable(self,stmt):
        pending = [stmt]
        while pending:
            node = pending.pop()
            if node.type == "identifier" and node.text in self.params:
                _need(self.forward and node.parent.type in ("arguments","argument_list")
                      and node.parent.parent.type in ("call","method_invocation","call_expression"))
                self.passed = True
            pending.extend(children(node))

    def _scan(self,rows,guard):
        _bound(len(guard)<=8)
        for stmt in rows:
            if self.guards is not None:
                return
            if stmt==self.stmt:
                self.guards = list(guard)
                return
            if _bare_return(stmt,self.lang):
                _bound(len(self.exits)<16)
                self.exits.append(dict(at=position(stmt),guard=list(guard)))
                return
            decision = handle_guards.split(stmt,self.lang,self.params,classify=self.classify,
                                            bare_return=True)
            if decision is not None:
                k,equal,yes,no = decision
                _bound(len(self.tests)<16)
                test = children(stmt)[0] if stmt.type=="expression_statement" else stmt
                if self.classify is None:
                    form = ("not",("input",k)) if equal else ("input",k)
                else:
                    form = k
                data = _lists(form)
                self.tests.append(dict(at=position(stmt),then=position(test.child_by_field_name("consequence")),
                                       formula=data,taken=_table(data,len(self.params))))
                ref = len(self.tests)
                self._scan(yes,guard+(ref,))
                self._scan(no,guard+(-ref,))
                continue
            if guard:
                # A declaration in an arm cannot create a local in its parent.
                _need(stmt.type in ("expression_statement","assignment_statement"))
            if self.expressions is None:
                self._stable(stmt)
            else:
                self.expressions.add(stmt, guard)
            self.steps.append((guard,stmt))
            _bound(len(self.steps)<=128)

    def paths(self):
        for row in range(1<<len(self.params)):
            if _reaches(row,self.tests,self.guards,self.exits):
                yield row,tuple(stmt for guard,stmt in self.steps if _matches(row,self.tests,guard))


def describe(fn,lang,stmt,site,kind,solve,unknown,mode,ev,file,*,forward=False):
    try:
        _need(stmt and stmt.type=="expression_statement")
        if lang in ("c","cpp"):
            root = fn.parent
            _bound(root.end_byte<=262144 and root.descendant_count<=8192)
            _need(not root.has_error and not any(x in root.text for x in (b"#",b"%:",b"??",b"\\")))
        plan = Prefix(fn,lang,stmt,mode,ev,file,forward)
        cases,matched = [],[]
        for row,prefix in plan.paths():
            if plan.passed:
                data = solve(prefix, dict(mode=mode, row=row, parameters=plan.positions))
            else:
                data = solve(prefix)
            if not data["complete"]:
                if data["status"]=="exhausted":
                    raise Exhausted(data["reasons"][0])
                raise Unsupported(data["reasons"][0])
            _need(data["comparison"] in ("present","absent"))
            if data["comparison"]=="present":
                matched.append(row)
            cases.append(dict(row=row,proof=data))
        if not cases:
            raise Unsupported("no input class reaches the selected observation")
        result = dict(kind=kind,status="solved",complete=True,reasons=[],branches=mode,
                      comparison="present" if matched else "absent",scope=position(fn),site=position(site),
                      assumptions=list(FLAGS if mode=="booleans" else NOTES),parameters=plan.positions,tests=plan.tests,guard=plan.guards,
                      inputCount=1<<len(plan.params),reachedRows=[c["row"] for c in cases],
                      matchingRows=matched,cases=cases,exits=plan.exits)
        if plan.passed:
            result["forwarded"] = True
        result["evidenceTag"] = digest(result)
        return result
    except (Unsupported,Exhausted) as err:
        return dict(unknown(str(err)),status=err.reason.value)
    except IndexLimit:
        return dict(unknown("branch declaration limit exceeded"),status="exhausted")
    except (_Unknown,Unresolved):
        return unknown("unsupported conditional storage prefix")


def checked_arm(tests,where,refs):
    from .review_sharing import _inside
    _need(type(refs) is list and len(refs)<=8 and all(type(ref) is int for ref in refs))
    # A Python one-statement block can have exactly the site's own span.
    def in_then(test):
        arm = test["then"]["byteOffset"]
        target = where["byteOffset"]
        return arm["start"]<=target["start"] and target["end"]<=arm["end"]

    enclosing = [(i+1)*(1 if in_then(test) else -1)
                 for i,test in enumerate(tests) if _inside(where,test["at"])]
    _need(refs==enclosing)


def _rows(f,side,path):
    _need(f["branches"] in ("zero-tests","booleans") and f["matchingRows"]==[])
    _need(f["assumptions"]==(FLAGS if f["branches"]=="booleans" else NOTES))
    forwarded = f.get("forwarded", False)
    _need(type(forwarded) is bool and (not forwarded or f["kind"] in ("object-sharing","object-writes")))
    return checked_rows(f,side,path,allow_no_tests=forwarded)


def checked_rows(f,side,path,*,allow_no_tests=False,allow_no_params=False):
    from .review_sharing import _point, _inside
    params,tests,guards = f["parameters"],f["tests"],f["guard"]
    scope,site = f["scope"],f["site"]
    _need(_point(scope,path) and _point(site,path) and _inside(site,scope)
          and site["byteOffset"]==side["byteOffset"])
    _need(type(params) is list and (0 if allow_no_params else 1)<=len(params)<=4 and type(tests) is list
          and (0 if allow_no_tests else 1)<=len(tests)<=16)
    _need(type(f["inputCount"]) is int and f["inputCount"]==1<<len(params))
    last = scope["byteOffset"]["start"]
    for p in params:
        _need(_point(p,path) and _inside(p,scope) and p["byteOffset"]["start"]>last)
        last = p["byteOffset"]["end"]
    for test in tests:
        _need(type(test) is dict and type(test["taken"]) is int
              and test["taken"]==_table(test["formula"],len(params))
              and _point(test["at"],path) and _inside(test["at"],scope)
              and _point(test["then"],path) and _inside(test["then"],test["at"])
              and last<test["at"]["byteOffset"]["start"]<site["byteOffset"]["start"])
        last = test["at"]["byteOffset"]["start"]
    checked_arm(tests,site,guards)
    exits = f["exits"]
    _need(type(exits) is list and len(exits)<=16)
    end = params[-1]["byteOffset"]["end"] if params else scope["byteOffset"]["start"]
    for item in exits:
        pos = item["at"]
        _need(_point(pos,path) and _inside(pos,scope) and item["guard"]
              and end<pos["byteOffset"]["start"]<pos["byteOffset"]["end"]<=site["byteOffset"]["start"])
        end = pos["byteOffset"]["end"]
        checked_arm(tests,pos,item["guard"])
    return [i for i in range(f["inputCount"]) if _reaches(i,tests,guards,exits)]


def check(f,side,path,verify):
    if f.get("comparison")!="absent":
        return ("match" if f.get("comparison")=="present" else "unknown"),None
    try:
        expected = _rows(f,side,path)
        _need(expected and f["reachedRows"]==expected and all(type(k) is int for k in f["reachedRows"]))
        _need(type(f["cases"]) is list and len(f["cases"])==len(expected))
        model = None
        for row,case in zip(expected,f["cases"],strict=True):
            p = case["proof"]
            _need(type(case["row"]) is int and case["row"]==row and type(p) is dict
                  and "branches" not in p and p["kind"]==f["kind"] and p["comparison"]=="absent"
                  and p["status"]=="solved" and p["complete"] is True and p["reasons"]==[]
                  and p["site"]["byteOffset"]==side["byteOffset"]
                  and (p["kind"] == "object-writes" or p.get("selection")=="argument"))
            if f.get("forwarded"):
                inputs = dict(row=row, mode=f["branches"], parameters=f["parameters"])
                _need(p["helperTrace"]["inputs"] == inputs and p["scope"] == f["scope"])
                reason,key = verify(p,side,path,inputs=inputs)
            else:
                reason,key = verify(p,side,path)
            _need(reason is None and (model is None or key==model))
            model = key
        _need(f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        return None,(f["branches"],len(f["parameters"]),model)
    except (KeyError,TypeError,ValueError,AttributeError,IndexError,RecursionError,Unsupported):
        return "unverified",None


def brief(f,info):
    if not f["complete"]:
        return
    info.update(conditional=True,comparison=f["comparison"],branches=f["branches"],
                inputCount=f["inputCount"],reachedRows=f["reachedRows"],matchingRows=f["matchingRows"],
                testLines=[test["at"]["line"] for test in f["tests"]],
                returnLines=[step["at"]["line"] for step in f["exits"]])
    proof = f["cases"][0]["proof"]
    if f.get("forwarded"):
        info["forwarded"] = True
    if f["kind"] in ("object-sharing", "object-writes") and "helperTrace" in proof:
        info["helperDecisions"] = sum(len(c["proof"].get("decisions", ())) for c in f["cases"])
        if f["matchingRows"]:
            example = next(c for c in f["cases"] if c["row"] == f["matchingRows"][0])
            selected = example["proof"]
            info["witnessRow"] = example["row"]
            if f["kind"] == "object-writes":
                from .object_writes import brief as writer_summary
                detail = {}
                writer_summary(selected, detail)
                info["writeSites"] = detail["writeSites"]
            else:
                info["relation"] = selected["relation"]
    for name in ("argument","originArgument","argumentIndex","countArgument","model","selection"):
        if name in proof:
            info[name] = proof[name]
