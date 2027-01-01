"""A finite identity partition relative to a single observation key."""
from .handle_protocol import _bounded

# Literal zero is 0, positive ids are interned constants, negative ids are
# source parameters in declaration order. One fresh class suffices because
# transitions never compare two non-selected keys.
MAX_KEYS = 256


def _classes(keys,target,arity,row):
    """Bits correspond to (selected constant or fresh, equal formal subset).

    The zero/nonzero row fixes all zero aliases. For a nonzero target every
    remaining formal may independently equal it. Its relation to non-target
    keys is unobservable. All reads of a formal reuse one bitset.
    """
    if target==0 or target<0 and not row & (1<<(arity+target)):
        aliases = {0:1}
        for i in range(arity):
            if not row & (1<<(arity-1-i)):
                aliases[-i-1] = 1
        return 1,aliases,(0,),1,(row^((1<<arity)-1),)
    if target<0:
        colors = (*sorted(k for k in keys if k>0),None)
        required = 1<<(arity+target)
    else:
        colors,required = (target,),0
    subsets = tuple(i for i in range(row+1) if i & row==i and i & required==required)
    width = len(subsets)
    # Each color occupies one group of adjacent bits.
    block = (1<<width)-1
    full = (1<<(width*len(colors)))-1
    repeat = full//block
    aliases = {k:block<<(i*width) for i,k in enumerate(colors) if k is not None}
    for i in range(arity):
        bit = 1<<(arity-1-i)
        aliases[-i-1] = repeat*sum(1<<j for j,mask in enumerate(subsets) if mask & bit)
    return full,aliases,colors,width,subsets


def _advance(states,step,hit):
    after = [0]*len(states)
    for state,bits in enumerate(states):
        if bits:
            after[state] |= bits & ~hit
            after[step[state]] |= bits & hit
    return after


def _outcome(machine,states,colors,width,subsets):
    mask = sum(1<<s for s,v in enumerate(states) if v)
    bad = mask & ~machine["allowed"]
    witness = None
    if bad:
        state = (bad & -bad).bit_length()-1
        bits = states[state]
        i = (bits & -bits).bit_length()-1
        group,instance = divmod(i,width)
        witness = dict(state=state,constant=colors[group],equalMask=subsets[instance])
    return mask,witness


def _one(machine,events,keys,arity,row):
    active,aliases,colors,width,subsets = _classes(keys,events[-1]["key"],arity,row)
    table = machine["transitions"]
    states = [active]+[0]*(len(table[0])-1)
    for event in events[:-1]:
        if event["role"]=="use":
            continue
        hit = aliases.get(event["key"],0)
        if not hit:
            continue
        states = _advance(states,table[event["operation"]],hit)
    return _outcome(machine,states,colors,width,subsets)


def visits(machine,events,arity,row):
    """One pass per distinct target token, reusing all visits to that token."""
    keys = {e["key"] for e in events}
    last = {e["key"]:i for i,e in enumerate(events) if e["role"]=="selected"}
    table = machine["transitions"]
    mask,first = 0,None
    for target,end in last.items():
        active,aliases,colors,width,subsets = _classes(keys,target,arity,row)
        states = [active]+[0]*(len(table[0])-1)
        for i,event in enumerate(events):
            if i>end:
                break
            if event["role"]=="selected" and event["key"]==target:
                seen,witness = _outcome(machine,states,colors,width,subsets)
                mask |= seen
                if witness and (first is None or i<first["event"]):
                    first = dict(witness,event=i,sites=event["sites"])
            elif event["role"]=="transition" and (hit:=aliases.get(event["key"],0)):
                states = _advance(states,table[event["operation"]],hit)
    return mask,first


def summarize(machine,paths,arity):
    masks = [0]*(1<<arity)
    examples = [None]*len(masks)
    for path in paths:
        if path["exit"] is not None:
            continue
        events = path["events"]
        _bounded(1<=len(events)<=96,"key event limit exceeded")
        keys = {event["key"] for event in events}
        for row in path["rows"]:
            masks[row],examples[row] = _one(machine,events,keys,arity,row)
    matching = [i for i,w in enumerate(examples) if w is not None]
    return dict(stateMasks=masks,matching=matching,comparison="present" if matching else "absent",
                witness=examples[matching[0]] if matching else None)
