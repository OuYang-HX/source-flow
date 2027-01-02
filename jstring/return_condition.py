"""Compare the observed branch with a predicate on an actual helper result."""
from .guarded_range import _preludes
from .loop_intervals import _at, _partition
from .loops import _COMPARE
from .range_callers import _inside
from .range_program import Machine, limit, need


def _observation(program):
    # The general site verifier has already required one terminal observation.
    pending = [program]
    while pending:
        block = pending.pop()
        if not block:
            continue
        last = block[-1]
        if last["op"]=="observe":
            return block
        if last["op"]=="if":
            pending.extend((last["then"],last["else"]))
        elif last["op"]=="switch":
            pending.extend(arm["body"] for arm in last["arms"])
    need(False,"missing condition block")


def _source(program):
    block = _observation(program)
    step = block[-1]
    test = step["arguments"][0][1]
    inline = [inv for group in _preludes(test) for inv in group]
    if inline:
        # The first operand of a logical connective is always evaluated.
        while test[0] in ("and","or","not"):
            test = test[1]
        need(len(inline)==1 and test[0]=="with" and _inside(step["at"],inline[0]["at"]),
             "expected exactly one unconditional helper in the selected test")
        return inline[0],"inline"
    need(len(block)>=3 and block[-2]["op"]=="set" and block[-3]["op"]=="invoke",
         "expected a returned value bound immediately before the test")
    invoke,store = block[-3:-1]
    expr = store["value"]
    need(expr==["read",invoke["slot"]] and type(expr[1]) is int and _inside(store["at"],invoke["at"])
         and store["at"]["byteOffset"]["end"]<=step["at"]["byteOffset"]["start"],
         "expected a whole helper call assigned before the test")
    return invoke,"binding"


class Checked(Machine):
    def truth(self,test,states):
        yes,no = self.split(test,states)
        for truth,branch in (("true",yes),("false",no)):
            for state in branch:
                value = self.term(["read",self.result_slot],state)
                self.reached.append((*state[:2],(truth,value)))


def evaluate(policy,evidence,lang,collect):
    source,context = _source(evidence["program"])
    machine = Checked(dict(policy,selection="condition",argument=0),lang)
    machine.result_slot = source["slot"]
    compare,threshold = _COMPARE[policy["operator"]],policy["threshold"]
    mismatches = 0
    first = None
    groups,checks = [],[]
    for i,frames in enumerate(evidence.get("routes",[()])):
        group = []
        for lo,hi,(actual,form) in machine.parts(evidence["program"],frames):
            group.append((lo,hi,actual))
            for a,b in _partition(lo,hi,[(form[0],form[1]-threshold)]):
                value = _at(form,a)
                expected = "true" if compare(value,threshold) else "false"
                row = [a,b,dict(actual=actual,expected=expected)]
                checks.append([i,*row] if frames else row)
                limit(len(checks)<=512)
                if expected!=actual:
                    mismatches += b-a+1
                    if first is None:
                        first = dict(input=a,returned=value,expected=expected,actual=actual)
                        if frames:
                            first["route"] = i
        groups.append(group)
    result = dict(mismatches=mismatches,firstMismatch=first,returnSite=source["at"],
                  returnContext=context,checkPieces=checks)
    return collect(policy,groups,differences=result)
