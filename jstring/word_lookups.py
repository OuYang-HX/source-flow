"""Relate a finite pattern to the actual value chosen on this path."""
from .range_program import need


def record(paths,node,op,operand,pattern,words):
    """A disjunction of paired tests preserves the original selector.

    Concatenation can produce a superset of the possible words. Matching
    the actual pattern expression in each pair removes impossible products.
    """
    mask = 0
    for i,word in enumerate(words):
        chosen = paths.record(node,"eq",pattern,word,len(word))
        paths.tests[-1]["lookup"] = [2*i,len(words)]
        matches = paths.record(node,op,operand,word,len(word))
        paths.tests[-1]["lookup"] = [2*i+1,len(words)]
        mask |= chosen & matches
    return mask


def groups(tests,activations,frames):
    i = 0
    lookups = []
    while i<len(tests):
        first = tests[i]
        if "lookup" not in first:
            i += 1
            continue
        position = first["lookup"]
        need(type(position) is list and len(position)==2 and type(position[1]) is int)
        n = position[1]
        need(1<=n<=4 and i+2*n<=len(tests) and first["op"]=="eq")
        other = tests[i+1]
        need(other["op"] in ("eq","starts","ends","contains") and first["node"]!=other["node"])
        mask = 0
        for j in range(2*n):
            item = tests[i+j]
            sample = other if j%2 else first
            label = item.get("lookup")
            need(label==[j,n] and all(type(k) is int for k in label)
                 and item["site"]==first["site"] and item["op"]==sample["op"]
                 and item["node"]==sample["node"] and item["size"]==tests[i+j-j%2]["size"]
                 and frames.get(i)==frames.get(i+j) and activations[i]==activations[i+j],
                 "inconsistent pattern choices")
            if not j%2:
                mask |= 1<<(i+j)
        lookups.append((i,mask))
        i += 2*n
    return lookups


def check(model,row):
    for i,pattern in model.lookups:
        start,active,mask = model.test_reach[i]
        if active & (1<<((row>>start) & mask)):
            need((row & pattern).bit_count()==1,"missing or ambiguous branch pattern")
