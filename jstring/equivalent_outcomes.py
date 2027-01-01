"""Narrow equivalence certificates on top of an already checked acyclic observation graph."""
from .argument_sources import _at
from .decision_errors import Unsupported
from .direct_calls import arguments
from .guards import _strip


def _leaf(nodes, i):
    # Identical primitive literals or direct reads of the very same parameter.
    row = nodes[i]
    if row["kind"] == "read" and len(row.get("edges", ())) == 1:
        i = row["edges"][0]["to"]
        return i if nodes[i]["kind"] == "parameter" else None
    if row["kind"] == "literal" and row.get("literalKind") in ("integer", "boolean", "string"):
        return i
    if row["kind"] == "parameter":
        return i
    return None


def _leaves(nodes, i):
    row = nodes[i]
    count = row.get("valueCount")
    if (row["kind"] not in ("guarded-values", "field", "element") or type(count) is not int
            or not 2 <= count <= 8 or count >= len(row.get("edges", ()))):
        return None
    leaves = [_leaf(nodes, edge["to"]) for edge in row["edges"][:count]]
    if None in leaves:
        return None
    head = nodes[leaves[0]]
    if head["kind"] == "parameter":
        return leaves if len(set(leaves)) == 1 else None
    kind = head["literalKind"]
    first = head["site"]
    span = first["byteOffset"]
    length = span["end"] - span["start"]
    if length > 512:
        return None
    for j in leaves[1:]:
        other = nodes[j]
        other_span = other["site"]["byteOffset"]
        if (other.get("literalKind") != kind or other["site"]["file"] != first["file"]
                or other_span["end"]-other_span["start"] != length):
            return None
    return leaves


def values(query, contents):
    def token(i):
        site = query.nodes[i]["site"]
        span = site["byteOffset"]
        return contents[site["file"]][span["start"]:span["end"]]

    matches = []
    for i in range(len(query.nodes)):
        leaves = _leaves(query.nodes, i)
        if not leaves:
            continue
        query.spend(len(leaves))
        kind = query.nodes[leaves[0]]["kind"]
        if kind == "parameter" or len({token(j) for j in leaves}) == 1:
            matches.append(dict(node=i, leaves=leaves, kind=kind))
    return matches


def _simple(ir, a, b):
    if a.type != b.type:
        return False
    if a.type == "identifier":
        decl = ir.bindings.declaration(a)
        return decl is not None and decl == ir.bindings.declaration(b)
    return a.type in {"integer", "number", "int_literal", "integer_literal", "number_literal",
                      "decimal_integer_literal", "true", "false", "string_literal", "string", "interpreted_string_literal"}


def paired(query, node, guards, actuals, returning):
    """Fold just a direct two-way diamond with the same complete observation on either arm."""
    if not guards or node.end_byte-node.start_byte > 4096:
        return None
    ir = query.unit.ir
    goal, = ir.selected(node)
    for block, edges in enumerate(ir.succ):
        if len(edges) != 2 or {label for _, label in edges} != {"true", "false"}:
            continue
        arms = [k for k, _ in edges]
        if goal not in arms or len(set(arms)) != 2:
            continue
        peer = arms[1-arms.index(goal)]
        if (len(ir.code[peer]) != 1 or ir.code[peer][0].conditional or len(ir.succ[goal]) != 1
                or ir.succ[peer] != ir.succ[goal] or len(ir.code[block]) != 1):
            continue
        pred = ir.code[block][0].action
        if pred.kind != "test" or not pred.value or _strip(pred.value) not in guards:
            continue
        if any(b != block and any(k in arms for k, _ in successors) for b, successors in enumerate(ir.succ)):
            continue
        other = ir.code[peer][0].action
        if other.kind != ("return" if returning else "expr"):
            continue
        sibling = ir.nodes[peer] if returning else other.value
        if not sibling or sibling.type != node.type or sibling.text != node.text:
            continue
        args = (other.value,) if returning else tuple(arguments(sibling, query.unit.lang))
        if (len(actuals) == len(args) and all(b and _simple(ir, a, b) for a, b in zip(actuals, args, strict=True))):
            return dict(guard=guards.index(_strip(pred.value)), peer=_at(query.file, sibling),
                        blocks=[block, goal, peer, ir.succ[goal][0][0]])
    return None


def native_reads(query, node):
    """An unresolved C++ call cannot write back in time across this verified acyclic CFG."""
    ir = query.unit.ir
    goal, = ir.selected(node)
    predecessors = [[] for _ in ir.succ]
    for k, targets in enumerate(ir.succ):
        for child, _ in targets:
            predecessors[child].append(k)
    work, reaches = [goal], {goal}
    for cur in work:
        for k in predecessors[cur]:
            if k not in reaches:
                work.append(k)
                reaches.add(k)
    exempt = set()
    for k, code in enumerate(ir.code):
        if len(code) == 1 and not code[0].conditional and code[0].action.kind == "expr":
            call = code[0].action.value
            if call and call.type == "call_expression" and (call == node or k not in reaches):
                args = call.child_by_field_name("arguments")
                if args and args.named_child_count == 1 and args.named_children[0].type in ("identifier", "number_literal"):
                    exempt.add(call)
    used = []

    def check(call):
        if call not in exempt:
            return False
        used.append(dict(site=_at(query.file, call), role="entry" if call == node else "non-reaching"))
        return True

    query.native_check = check
    return used


def project(nodes, roots, slots, outputs, equivalent, paired_site):
    from .argument_dependency import dependencies, with_occurrence
    masks, data, tests = dependencies(nodes, roots, slots, conditions=True,
                                      merged={proof["node"] for proof in equivalent})
    if paired_site is not None:
        masks[outputs + paired_site["guard"]] = 0
    masks, tests, occurrence = with_occurrence(masks, tests, outputs)
    return masks, data[:outputs], tests, occurrence



def replay(f, side, nodes, roots, slots, outputs, structural):
    """Replay the selected proof over the complete original graph. Source text stays private."""
    from .review_dependency import _inside
    from .review_queue import _clear

    def require(ok):
        if not ok:
            raise Unsupported("invalid observation equivalence evidence")

    merges, twin, sites = f.get("equivalentValues"), f.get("pairedObservation"), f.get("nativeReadSites")
    sizes = f.get("evidenceSizes")
    require(type(merges) is list and len(merges) <= len(nodes) and type(sites) is list and len(sites) <= 32
            and type(sizes) is list and sizes == [len(merges), int("pairedObservation" in f), len(sites)]
            and all(type(k) is int for k in sizes) and f.get("structuralDependencies") == structural
            and all(type(mask) is int for mask in f["structuralDependencies"]))
    last = -1
    for proof in merges:
        require(_clear(proof) and type(proof.get("node")) is int and last < proof["node"] < len(nodes))
        last = proof["node"]
        leaves = _leaves(nodes, last)
        require(leaves and proof.get("leaves") == leaves and all(type(j) is int for j in proof["leaves"])
                and proof.get("kind") == nodes[leaves[0]]["kind"])
    site, entry = f["site"], f["entry"]
    span = site["byteOffset"]
    if "pairedObservation" in f:
        require(_clear(twin) and type(twin.get("guard")) is int
                and 0 <= twin["guard"] < len(roots)-outputs)
        test = nodes[roots[outputs+twin["guard"]]]["site"]
        peer, blocks = twin.get("peer"), twin.get("blocks")
        require(_inside(entry, [peer], allow_tail=True) and type(blocks) is list and len(blocks) == 4
                and all(type(b) is int and 0 <= b < 256 for b in blocks) and len(set(blocks)) == 4)
        other = peer["byteOffset"]
        require(test["byteOffset"]["end"] < min(span["start"], other["start"])
                and span["end"]-span["start"] == other["end"]-other["start"]
                and (other["end"] < span["start"] or span["end"] < other["start"]))
    if sites:
        require(side["language"] == "cpp" and "selection" not in f and "storage" not in f)
        observed = set()
        for item in sites:
            require(_clear(item) and _inside(entry, [item.get("site")]))
            p = item["site"]
            start, end = (p["byteOffset"][k] for k in ("start", "end"))
            require(start not in observed and (item.get("role") == "entry" and p == site
                    or item.get("role") == "non-reaching" and (end <= span["start"] or start >= span["end"])))
            observed.add(start)
    return project(nodes, roots, slots, outputs, merges, twin)
