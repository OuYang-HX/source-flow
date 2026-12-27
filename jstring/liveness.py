"""Block-level live local variables on a bounded, intraprocedural CFG."""
from collections import defaultdict, deque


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
            locations.append((pos["end"] - pos["start"], pos["start"], pos["end"], block["id"]))
    locations.sort()
    variables = []
    work = 0
    for index, symbol in enumerate(declarations):
        variables.append(dict(id=index, name=symbol["name"], declaration=symbol["declaration"]))
        for field, mask in (("reads", reads), ("writes", writes)):
            for event in symbol[field]:
                work += len(locations)
                if work > 500_000:
                    return unknown("liveness location limit exceeded")
                span = event["byteOffset"]
                owner = next((i for _, start, end, i in locations
                              if start <= span["start"] and end >= span["end"]), None)
                if owner is None:
                    return unknown("local access outside modeled blocks")
                mask[owner] |= 1 << index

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

    def ids(mask):
        return [i for i in range(len(variables)) if mask & (1 << i)]

    result = []
    for block in blocks:
        i = block["id"]
        result.append(dict(id=i, line=block["line"], byteOffset=block["byteOffset"],
                           reads=ids(reads[i]), writes=ids(writes[i]),
                           liveIn=ids(live_in[i]), liveOut=ids(live_out[i])))
    return {"complete": True, "reasons": [], "variables": variables, "blocks": result}
