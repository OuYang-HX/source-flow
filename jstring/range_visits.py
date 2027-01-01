"""Ordered argument observations under an explicit effect-free marker contract."""
from .range_program import HIGH, LOW, limit, need


def record(machine,step,states,depth):
    contract = machine.contract
    need(machine.finite and "observer" in contract and step["observer"]==contract["observer"])
    args = step["arguments"]
    i = contract["argument"]
    need(type(args) is list and 0<=i<len(args)<=16,"missing observer argument")
    for state in states:
        lo,hi,_ = state
        # All arguments are evaluated. A fault in a sibling prevents observation.
        values = [machine.term(arg,state) for arg in args]
        slope,offset = values[i]
        need(slope==0 and contract["minParameter"]<=lo<=hi<=contract["maxParameter"])
        machine.visits += hi-lo+1
        limit(machine.visits<=4096)
        for x in range(lo,hi+1):
            machine.charge(depth)
            machine.series.setdefault(x,[]).append(offset)


def summarize_visits(machine):
    need(machine.series,"no input reaches the observer")
    low,high = machine.contract["minAllowed"],machine.contract["maxAllowed"]
    minimum,maximum = HIGH,LOW
    below = above = 0
    first = None
    pieces = []
    for x,values in sorted(machine.series.items()):
        if pieces and pieces[-1][1]+1==x and pieces[-1][2]==values:
            pieces[-1][1] = x
        else:
            pieces.append([x,x,values])
        for visit,value in enumerate(values,1):
            minimum,maximum = min(minimum,value),max(maximum,value)
            below += value<low
            above += value>high
            if first is None and not low<=value<=high:
                first = dict(input=x,visit=visit,value=value)
    return dict(reached=len(machine.series),observations=machine.visits,below=below,above=above,
                minimum=minimum,maximum=maximum,firstViolation=first,pieces=pieces,
                comparison="present" if first is not None else "absent")


def first_change(first):
    """Keep model context bounded even when visits have a long common prefix."""
    left,right = first["before"] or [],first["after"] or []
    i = 0
    while i<min(len(left),len(right)) and left[i]==right[i]:
        i += 1
    first.update(visit=i+1,before=left[i] if i<len(left) else None,after=right[i] if i<len(right) else None)
