"""Reachable cyclic regions shared by the object and scalar passes."""


def cyclic(edges, successors):
    """Find exactly the blocks in cycles, only paying for SCCs if there is a loop."""
    if not any(e["kind"] in {"back", "continue"} for e in edges):
        return set()
    stack, active, cyclic = [], set(), set()
    numbers, low = {}, {}

    def visit(v):
        numbers[v] = low[v] = len(numbers)
        stack.append(v)
        active.add(v)
        for w in successors[v]:
            if w not in numbers:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in active:
                low[v] = min(low[v], numbers[w])
        if low[v] == numbers[v]:
            group = []
            while True:
                w = stack.pop()
                active.remove(w)
                group.append(w)
                if w == v:
                    break
            if len(group) > 1 or v in successors[v]:
                cyclic.update(group)

    visit(0)
    return cyclic
