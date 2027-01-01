"""Trim earlier, unrelated computations while preserving shared operand indices."""


def slice_steps(history,last):
    needed,remap,steps = {last},{},[]
    for i in range(last,-1,-1):
        if i in needed:
            needed.update(history[i]["sources"])
    for i in sorted(needed):
        step = history[i]
        remap[i] = len(steps)
        steps.append(dict(step,sources=[remap[k] for k in step["sources"]]))
    return steps
