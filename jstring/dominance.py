"""Bounded dominance and edge-labelled control dependence for a unit CFG."""
from collections import deque


def _tree(root, successors, predecessors, allowed):
    """Intersect dominator sets on paths from root, ignoring unreachable inputs."""
    size = len(successors)
    parents = [None] * size
    if root not in allowed:
        return parents, set()
    order, seen = [root], {root}
    for block in order:
        for target in successors[block]:
            if target in allowed and target not in seen:
                order.append(target)
                seen.add(target)

    # Each bit can disappear at most once. Process in traversal order so that
    # straight-line regions converge on the first pass regardless of block IDs.
    full = sum(1 << i for i in seen)
    masks = [full] * size
    masks[root] = 1 << root
    queue = deque(order[1:])
    queued = set(queue)
    budget = 65536
    while queue:
        block = queue.popleft()
        queued.remove(block)
        budget -= 1 + len(predecessors[block]) + len(successors[block])
        if budget < 0:
            raise ValueError("dominance iteration limit exceeded")
        mask = full
        for source in predecessors[block]:
            if source in seen:
                mask &= masks[source]
        mask |= 1 << block
        if mask == masks[block]:
            continue
        masks[block] = mask
        for target in successors[block]:
            if target != root and target in seen and target not in queued:
                queue.append(target)
                queued.add(target)

    # A block's strict dominators are precisely its parent's dominators
    # (including the parent). Index those sets instead of expanding all pairs.
    by_mask = {masks[i]: i for i in seen}
    for i in order[1:]:
        parents[i] = by_mask[masks[i] ^ (1 << i)]
    return parents, seen


def dominance(graph: dict) -> dict:
    """Analyze reachable blocks. Postdominance quantifies over paths to exit."""
    def unknown(reasons):
        return dict(complete=False, reasons=reasons, immediateDominators=[],
                    immediatePostDominators=[], canReachExit=[], controlDependencies=[])

    if not graph["complete"]:
        return unknown(graph["reasons"])
    count = len(graph["blocks"])
    if not 2 <= count <= 256 or len(graph["edges"]) > 1024:
        return unknown(["dominance size limit exceeded"])
    forward = [[] for _ in range(count)]
    backward = [[] for _ in range(count)]
    for edge in graph["edges"]:
        src, dst = edge["from"], edge["to"]
        forward[src].append(dst)
        backward[dst].append(src)
    try:
        dom, reachable = _tree(0, forward, backward, range(count))
        post, terminating = _tree(1, backward, forward, reachable)
    except ValueError as exc:
        return unknown([str(exc)])

    # For edge A -> B, walk from B to (but excluding) A's immediate
    # postdominator. A loop header can be control dependent on itself.
    dependencies = set()
    budget = 65536
    for edge in graph["edges"]:
        src, dst = edge["from"], edge["to"]
        if src not in terminating or dst not in terminating:
            continue
        while dst is not None and dst != post[src]:
            budget -= 1
            if budget < 0 or len(dependencies) >= 4096:
                return unknown(["control dependence limit exceeded"])
            dependencies.add((src, dst, edge["kind"]))
            dst = post[dst]
    return dict(complete=True, reasons=[], immediateDominators=dom,
                immediatePostDominators=post,
                canReachExit=[i in terminating if i in reachable else None for i in range(count)],
                controlDependencies=[{"from": a, "to": b, "kind": k}
                                     for a, b, k in sorted(dependencies)])
