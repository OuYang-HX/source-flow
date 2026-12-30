"""Block-level live local variables on a bounded, intraprocedural CFG."""
from bisect import bisect_right
from collections import defaultdict, deque


def _disjoint(ordered):
    """The common case. Nested or intersecting spans use the ordered containment rule."""
    return all(ordered[i - 1][1] <= ordered[i][0] for i in range(1, len(ordered)))


def liveness(symbols: dict, graph: dict) -> dict:
    """Return live sets keyed by declaration IDs, preserving lexical shadowing."""
    reasons = list(dict.fromkeys(symbols["reasons"] + graph["reasons"]))

    def unknown(message):
        return {"complete": False, "reasons": [*reasons, message], "blocks": [], "variables": []}

    if not symbols["complete"] or not graph["complete"]:
        return unknown("requires complete local bindings and control flow")
    blocks = graph["blocks"]
    declarations = symbols["symbols"]
    if len(blocks) > 512 or len(declarations) > 128:
        return unknown("liveness size limit exceeded")
    reads = defaultdict(int)
    writes = defaultdict(int)
    locations = []
    for block in blocks:
        pos = block["byteOffset"]
        if pos["start"] < pos["end"]:
            locations.append((pos["start"], pos["end"], block["id"]))
    locations.sort()
    # Prefer a logarithmic lookup for disjoint statement blocks. The original
    # location budget still charges every eligible block for each access.
    starts = [a for a, _, _ in locations] if _disjoint(locations) else None
    fallback = None
    variables = []
    work = 0
    for index, symbol in enumerate(declarations):
        # The caller may publish the symbol and flow facts side by side.
        declaration = symbol["declaration"].copy()
        declaration["byteOffset"] = declaration["byteOffset"].copy()
        variables.append(dict(id=index, name=symbol["name"], declaration=declaration))
        bit = 1 << index
        for field, mask in (("reads", reads), ("writes", writes)):
            for event in symbol[field]:
                work += len(locations)
                if work > 500_000:
                    return unknown("liveness location limit exceeded")
                span = event["byteOffset"]
                start, end = span["start"], span["end"]
                if starts is not None and start < end:
                    j = bisect_right(starts, start) - 1
                    owner = locations[j][2] if j >= 0 and end <= locations[j][1] else None
                else:
                    # The shortest containing span wins, then start, end and id.
                    if fallback is None:
                        fallback = sorted((b-a, a, b, i) for a, b, i in locations)
                    owner = next((i for _, a, b, i in fallback if a <= start and b >= end), None)
                if owner is None:
                    return unknown("local access outside modeled blocks")
                mask[owner] |= bit

    successors, predecessors = defaultdict(set), defaultdict(set)
    for edge in graph["edges"]:
        a, b = edge["from"], edge["to"]
        successors[a].add(b)
        predecessors[b].add(a)

    # A read and write in one block conservatively count as a use at entry.
    # Bitsets monotonically grow. Only predecessors of changed entries need work.
    queue = deque(block["id"] for block in reversed(blocks))
    queued = set(queue)
    live_in, live_out = defaultdict(int), defaultdict(int)
    budget = 65536
    while queue:
        i = queue.popleft()
        queued.remove(i)
        budget -= 1 + len(successors[i])
        if budget < 0:
            return unknown("liveness iteration limit exceeded")
        out = 0
        for target in successors[i]:
            out |= live_in[target]
        live_out[i] = out
        incoming = reads[i] | (out & ~writes[i])
        if incoming != live_in[i]:
            live_in[i] = incoming
            for source in predecessors[i] - queued:
                queue.append(source)
                queued.add(source)

    # Copies keep each rendered list independent even when a mask repeats.
    decoded = {0: []}

    def ids(mask):
        if (known := decoded.get(mask)) is not None:
            return known.copy()
        pending = mask
        result = []
        while pending:
            bit = pending & -pending
            result.append(bit.bit_length() - 1)
            pending ^= bit
        decoded[mask] = result
        return result.copy()

    result = []
    for block in blocks:
        i = block["id"]
        result.append(dict(id=i, line=block["line"], byteOffset=block["byteOffset"].copy(),
                           reads=ids(reads[i]), writes=ids(writes[i]),
                           liveIn=ids(live_in[i]), liveOut=ids(live_out[i])))
    return {"complete": True, "reasons": [], "variables": variables, "blocks": result}
