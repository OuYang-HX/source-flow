"""Upstream control paths when a callee reads no actual argument."""
from .arguments import _at
from .decision_errors import Exhausted
from .range_program import need


def trace(query,file,unit):
    """Control calls use a separate id space and never create a data leaf."""
    owner = file,unit.node
    parents = []
    query.active.add(owner)
    try:
        for edge in query.incoming(file,unit):
            query.spend(1+edge.site.descendant_count)
            need((edge.target.file,edge.target.unit)==owner,"misplaced control call")
            if query.next_control<=-64:
                raise Exhausted("control call limit exceeded")
            query.next_control -= 1
            index = query.next_control
            parent = query.callers.unit_for(edge.owner,unit.lang)
            query.segment(edge.file,parent,(),True,control=(edge.site,index))
            parents.append(dict(invocation=index,call=_at(edge.file,edge.site),
                                owner=_at(edge.file,edge.owner),target=_at(file,unit.node)))
    finally:
        query.active.remove(owner)
    return parents


def verify(stages,calls,joined):
    """Every control reference points to an earlier stage and its own caller."""
    parents,seen,used = {},{},{}
    next_data = 0
    for i,stage in enumerate(stages):
        inv = stage["invocation"]
        if i==len(stages)-1:
            need(inv is None,"expected a final observation")
        else:
            need(type(inv) is int and inv not in seen,"invalid caller stage id")
            if inv>=0:
                need(inv==next_data and inv in calls and stage["call"]==calls[inv],
                     "caller test placed on wrong invocation")
                next_data += 1
            else:
                need(joined,"unexpected control-only caller")
        if "controlParents" in stage:
            group = stage["controlParents"]
            need(joined and type(group) is list and 1<=len(group)<=64,"invalid control call set")
            ids = []
            for link in group:
                need(type(link) is dict and link.keys()=={"invocation","call","owner","target"})
                index = link["invocation"]
                need(type(index) is int and index<0 and index in seen and index not in ids
                     and link["call"]==seen[index]["call"] and link["owner"]==seen[index]["owner"]
                     and link["target"]==stage["owner"],"misplaced control call")
                ids.append(index)
            for k in ids:
                need(used.setdefault(k,group)==group,"inconsistent control caller set")
            parents[inv] = group
        seen[inv] = stage
    need(set(calls)==set(range(next_data)) and set(used)=={k for k in seen if k is not None and k<0}
         and set(used)==set(range(-len(used),0)),"missing caller condition")
    return parents,len(used)
