"""Bounded response paths after entry into a single ordinary exception handler."""
import re

from . import boolean_expression
from .arguments import _at
from .boolean_contract import _public, _read
from .boolean_domain import _domain, _evaluate, _witness
from .decision_errors import Exhausted, Unsupported
from .event_order import _Unknown
from .model import children
from .name_checks import _ECMA
from .predicates import parts
from .range_program import need
from .shape_schema import digest
from .structure import enclosing, position


LANGS = _ECMA | {"python","java","cpp"}
BLOCKS = {"block","statement_block","compound_statement"}
NOTES = ["entry into the selected handler is assumed, no prediction of exception dispatch or cleanup",
         "independent primitive Boolean parameter values at handler entry, last parameter varies fastest",
         "the declared direct action completes normally, no implicit transfers or hidden writes",
         "silent means normal fallthrough without the action, unreported also includes explicit exits"]
_SHAPE = "expected a plain handler with Boolean tests, direct actions, empty returns or rethrows"


def bind(obj):
    from .contracts import _shape, _require
    _require(type(obj) is dict,"expected a response contract")
    _shape(obj,"property","action")
    _require(obj["property"] in ("empty","silent","unreported") and type(obj["action"]) is str
             and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}",obj["action"]),
             "expected empty, silent or unreported with a simple action name")
    return dict(obj)


def unknown(reason):
    return dict(kind="handler-response",status="unsupported",comparison="unknown",
                complete=False,reasons=[reason],assumptions=[])


def _expect(ok):
    need(ok,_SHAPE)


def _limit(ok):
    if not ok:
        raise Exhausted("handler program limit exceeded")


def _catch(node,lang):
    rows = children(node)
    _expect(rows and rows[-1].type in BLOCKS)
    var = None
    if lang=="java":
        _expect(len(rows)==2 and rows[0].type=="catch_formal_parameter")
        var = rows[0].child_by_field_name("name")
        _expect(var)
    elif lang=="cpp":
        params = node.child_by_field_name("parameters")
        _expect(params and rows==[params,rows[-1]])
        if children(params):
            args = children(params)
            _expect(len(args)==1 and args[0].type=="parameter_declaration")
            var = args[0].child_by_field_name("declarator")
            if var and var.type=="reference_declarator":
                names = children(var)
                _expect(len(names)==1)
                var = names[0]
    elif lang=="python":
        _expect(all(t.type!="*" for t in parts(node)))
        value = node.child_by_field_name("value")
        if value and value.type=="as_pattern":
            alias = value.child_by_field_name("alias")
            _expect(alias and len(children(alias))==1)
            var = children(alias)[0]
    else:
        var = node.child_by_field_name("parameter")
    _expect(var is None or var.type=="identifier")
    return var,rows[-1]


class _Lower:
    def __init__(self,flow,file,node,unit,policy):
        lang,owner = unit.lang,unit.node
        caught = "except_clause" if lang=="python" else "catch_clause"
        need(lang in LANGS and node.type==caught and not node.has_error and enclosing(node)==owner
             and node.parent.type=="try_statement" and node.parent.parent==owner.child_by_field_name("body"),
             "expected an ordinary handler on a direct try statement")
        boolean_expression._context(flow,file,owner,lang)
        _expect(not flow.ev.root_of(file).has_error)
        if lang=="java":
            _expect(b"\\u" not in owner.text)
        self.flow,self.file,self.lang = flow,file,lang
        self.params = tuple(boolean_expression._parameters(flow,file,owner,lang,True))
        _limit(len(self.params)<=12 and node.descendant_count<=2048)
        names = tuple(p.text for p in self.params)
        _expect(all(n.isascii() for n in names))
        if names:
            boolean_expression._validate_names(tuple(n.decode("ascii") for n in names),lang)
        self.var,self.body = _catch(node,lang)
        self.action = policy["action"].encode()
        _expect(self.action not in names and (not self.var or self.var.text not in (*names,self.action)))
        self.remaining = 128

    def action_call(self,call):
        key = call.child_by_field_name("name" if self.lang=="java" else "function")
        args = call.child_by_field_name("arguments")
        _expect(call.type in ("method_invocation","call_expression","call") and key
                and key.type=="identifier" and key.text==self.action and args and parts(call)==[key,args])
        operands = children(args)
        _expect(not operands or len(operands)==1 and self.var and operands[0].type=="identifier"
                and operands[0].text==self.var.text)
        return dict(action=position(key),caught=bool(operands))

    def arm(self,node,depth):
        if node.type=="else_clause":
            items = children(node)
            _expect(len(items)==1)
            node = items[0]
        return self.block(children(node) if node.type in BLOCKS else [node],depth+1)

    def block(self,rows,depth=0):
        _limit(depth<=12)
        code = []
        for row in rows:
            self.remaining -= 1
            _limit(self.remaining>=0)
            kind = row.type
            if kind in ("empty_statement","pass_statement"):
                continue
            if kind in BLOCKS:
                code.extend(self.arm(row,depth))
                continue
            step = dict(at=position(row))
            items = children(row)
            if kind=="expression_statement":
                if not items and self.lang=="cpp" and [p.type for p in parts(row)]==[";"]:
                    continue
                _expect(len(items)==1)
                if self.lang=="python" and items[0].type=="ellipsis":
                    continue
                step.update(op="action",**self.action_call(items[0]))
            elif kind=="return_statement":
                _expect(not items)
                step["op"] = "return"
            elif kind in ("throw_statement","raise_statement"):
                _expect((not items and self.lang in ("python","cpp")) or
                        (self.lang!="cpp" and len(items)==1 and self.var and items[0].type=="identifier"
                         and items[0].text==self.var.text))
                step["op"] = "rethrow"
            elif kind=="if_statement":
                cond = row.child_by_field_name("condition")
                yes = row.child_by_field_name("consequence")
                no = row.children_by_field_name("alternative")
                _expect(cond and yes and len(no)<=1 and items==[cond,yes,*no])
                if cond.type=="condition_clause":
                    seq = parts(cond)
                    _expect(len(seq)==3 and seq[0].type=="(" and seq[-1].type==")")
                    cond = seq[1]
                form,_,_ = boolean_expression.parse_condition(self.flow,self.file,self.lang,cond,self.params)
                step.update(op="if",test=_public(form),condition=position(cond))
                step["then"] = self.arm(yes,depth)
                step["else"] = self.arm(no[0],depth) if no else []
            else:
                raise Unsupported(_SHAPE)
            code.append(step)
        return code

    def evidence(self):
        return dict(parameters=[position(p) for p in self.params],binding=position(self.var) if self.var else None,
                    body=position(self.body),program=self.block(children(self.body)))


def replay(proof,site,path,policy):
    from .review_observations import _point
    params,body,binding = proof["parameters"],proof["body"],proof["binding"]
    _expect(type(params) is list and len(params)<=12 and _point(body,path))
    def start(loc):
        return loc["byteOffset"]["start"]
    def end(loc):
        return loc["byteOffset"]["end"]
    prior = 0
    for p in params:
        _expect(_point(p,path) and prior<=start(p))
        prior = end(p)
    _expect(prior<=start(site)<start(body)<end(body)<=end(site))
    if binding is not None:
        _expect(_point(binding,path) and start(site)<start(binding)<end(binding)<=start(body))
    radices,strides,columns,full = _domain((False,)*len(params)) if params else ((),(),(),1)
    actions = []
    remaining = 128
    reported = returns = throws = 0

    def run(code,active,lo,hi,depth=0):
        nonlocal reported,returns,throws,remaining
        _expect(type(code) is list)
        _limit(depth<=12)
        for row in code:
            remaining -= 1
            _limit(remaining>=0)
            at,op = row["at"],row["op"]
            _expect(_point(at,path) and lo<=start(at)<end(at)<=hi)
            if op=="if":
                cond = row["condition"]
                _expect(_point(cond,path) and start(at)<start(cond)<end(cond)<end(at))
                test,refs = _read(row["test"],False)
                _expect(all(i<len(params) for i in refs))
                truth = _evaluate(test,columns,full).yes
                yes,mid = run(row["then"],active & truth,end(cond),end(at),depth+1)
                no,_ = run(row["else"],active & ~truth,mid,end(at),depth+1)
                active = yes | no
            elif op=="action":
                call,caught = row["action"],row["caught"]
                _expect(_point(call,path) and start(call)==start(at) and end(call)<end(at)
                        and end(call)-start(call)==len(policy["action"])
                        and type(caught) is bool and (not caught or binding is not None))
                actions.append(dict(line=call["line"],reached=active.bit_count(),caught=caught))
                reported |= active
            elif op in ("return","rethrow"):
                if op=="return":
                    returns |= active
                else:
                    throws |= active
                active = 0
            else:
                raise Unsupported(_SHAPE)
            lo = end(at)
        return active,lo

    normal,_ = run(proof["program"],full,start(body),end(body))
    _expect((normal|returns|throws)==full and not (normal & returns or returns & throws or normal & throws))
    missing = full ^ reported
    silent = normal & missing
    answer = dict(rows=full.bit_count(),reported=reported.bit_count(),returns=returns.bit_count(),
                  rethrows=throws.bit_count(),normal=normal.bit_count(),empty=not proof["program"],
                  unreported=missing.bit_count(),silent=silent.bit_count(),actionSites=actions,
                  firstSilent=_witness(silent,strides,radices),firstUnreported=_witness(missing,strides,radices))
    return dict(**answer,comparison="present" if answer[policy["property"]] else "absent")


def describe(flow,file,node,unit,*,contract):
    try:
        proof = _Lower(flow,file,node,unit,contract).evidence()
        site = _at(file,node)
        result = dict(kind="handler-response",status="solved",complete=True,policy=contract,site=site,
                      assumptions=NOTES[:],reasons=[],**proof,**replay(proof,site,file,contract))
        result["evidenceTag"] = digest(result)
        return result
    except (Exhausted,RecursionError):
        return dict(unknown("handler program limit exceeded"),status="exhausted")
    except (Unsupported,_Unknown) as exc:
        return unknown(str(exc) or _SHAPE)


def check(f,side,path):
    from .review_inputs import _site
    if f.get("comparison")=="present":
        return "response-witness",None
    try:
        policy = bind(f["policy"])
        at = f["site"]
        _expect(side["language"] in LANGS and _site(at) and at["file"]==path and at["line"]==side["line"]
                and at["byteOffset"]==side["byteOffset"] and f["assumptions"]==NOTES
                and f["evidenceTag"]==digest({k:v for k,v in f.items() if k!="evidenceTag"}))
        result = replay(f,at,path,policy)
        _expect(result["comparison"]=="absent" and digest(result)==digest({k:f[k] for k in result}))
        return None,(policy,len(f["parameters"]))
    except (KeyError,IndexError,ValueError,AttributeError,TypeError,RecursionError):
        return "unverified",None
