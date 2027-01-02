"""Find the acyclic source prefix that can first reach a selected expression."""
from .ir import contains
from .local_flags import _steps
from .range_program import need


def prefix(unit,selected):
    ir = unit.ir
    candidates = [(b,ins) for b,code in enumerate(ir.code) for ins in code
                  if ins.action.value is not None and contains(ins.action.value,selected)]
    need(len(candidates)==1,"expected one selected value in a statement")
    goal,instruction = candidates[0]
    need(ir.blocks[goal]["reachable"] and len(ir.code[goal])==1 and not instruction.conditional
         and instruction.action.kind in ("bind","test","return","expr"),"unconfirmed expression host")
    root = instruction.action.value
    while root.type in ("condition_clause","expression_list"):
        need(root.named_child_count==1,"expected a single selected value")
        root = root.named_child(0)
    # Discard edges that cannot reach the host, including every continuation
    # after it. Such arms contribute no rows to the observation.
    reverse = [[] for _ in ir.blocks]
    for i,edges in enumerate(ir.succ):
        if i!=goal and ir.blocks[i]["reachable"]:
            for dest,_ in edges:
                reverse[dest].append(i)
    keep,todo = {goal},[goal]
    while todo:
        for index in reverse[todo.pop()]:
            if index not in keep:
                keep.add(index)
                todo.append(index)
    need(not any(dst in keep for dst,_ in ir.succ[goal]),"observation may be revisited in a loop")
    edges = [[(dst,arm) for dst,arm in row if dst in keep] if i in keep and i!=goal else []
             for i,row in enumerate(ir.succ)]
    order = [i for i,*_ in _steps(unit,dict(blocks=ir.blocks),edges) if i in keep]
    need(order[0]==0 and order[-1]==goal,"unconfirmed control prefix")
    return root,order
