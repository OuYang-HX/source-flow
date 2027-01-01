"""Exact comparison of two ordered, disjoint integer partitions."""
from .range_program import need


def _at(term,x):
    if term is None:
        return None
    return term[0] if len(term)==1 else term[0]*x+term[1]


def _same(left,right,lo,hi):
    """Count equal values and find the first mismatch on a shared interval."""
    if left==right:
        return hi-lo+1,None
    if len(left)==1:
        return 0,lo
    m,b = left[0]-right[0],left[1]-right[1]
    if m:
        root,rem = divmod(-b,m)
        if not rem and lo<=root<=hi:
            return 1,(None if lo==hi else lo+int(root==lo))
    return 0,lo


def compare(old,new,minimum,maximum):
    """Each row is [lo,hi,slope,offset] or [lo,hi,truth]."""
    cuts = {minimum,maximum+1}
    for group in old,new:
        last = minimum-1
        for a,b,*_ in group:
            need(last<a<=b<=maximum)
            cuts.update((a,b+1))
            last = b
    edges = sorted(cuts)
    i = j = 0
    added = removed = different = same = neither = 0
    first = None
    for lo,end in zip(edges,edges[1:]):
        while i<len(old) and old[i][1]<lo:
            i += 1
        while j<len(new) and new[j][1]<lo:
            j += 1
        left = old[i][2:] if i<len(old) and old[i][0]<=lo else None
        right = new[j][2:] if j<len(new) and new[j][0]<=lo else None
        n = end-lo
        if left is None and right is None:
            neither += n
            continue
        if left is None:
            added += n
            cause,x = "added",lo
        elif right is None:
            removed += n
            cause,x = "removed",lo
        else:
            equal,x = _same(left,right,lo,end-1)
            same += equal
            different += n-equal
            cause = "value"
        if first is None and x is not None:
            first = dict(input=x,change=cause,before=_at(left,x),after=_at(right,x))
    need(added+removed+different+same+neither==maximum-minimum+1)
    return dict(added=added,removed=removed,different=different,same=same,neither=neither,first=first)
