"""Optional block feasibility in the same bounded abstract execution as state."""

from .domain import MAX_EVIDENCE
from .structure import position


def unknown(reasons):
    return dict(complete=False, reasons=list(reasons), kind="block-reachability",
                mayReach=None, selectedBlocks=[], reachedBlocks=[], excludedBlocks=[], evidence=[])


def describe(analysis, node, resolver=None):
    """Only inspect a completed predecessor closure. Empty block records count.

    Block reachability says nothing about evaluation of a short-circuit operand
    or whether any concrete caller actually takes the path.
    """
    if analysis.reasons:
        from .completion import exclude
        return exclude(analysis, node, resolver) or unknown(analysis.reasons)
    ir = analysis.ir
    whole = node == ir.node
    selected = list(range(2, len(ir.code))) if whole else sorted(set(ir.selected(node)))
    if any(i < 2 for i in selected) or (not selected and not whole):
        return unknown(["no selected executable block"])
    if not analysis.done.issuperset(selected):
        return unknown(["incomplete predecessor closure"])
    reached = [i for i in selected if i in analysis.observed]
    excluded = [i for i in selected if i not in analysis.observed]
    # Walk back through the excluded region to its boundary. Only a visited
    # condition can explain an absent successor in an otherwise connected CFG.
    edges = []
    if excluded:
        incoming = {}
        for edge in ir.edges:
            incoming.setdefault(edge["to"], []).append((edge["from"], edge["kind"]))
        seen = set(excluded)
        work = excluded.copy()
        while work:
            dst = work.pop()
            for src, arm in incoming.get(dst, ()):
                if src not in analysis.done or src == 1:
                    return unknown(["incomplete predecessor closure"])
                if src in analysis.observed:
                    if arm not in {"true", "false"}:
                        return unknown(["unexplained control edge"])
                    if len(edges) >= MAX_EVIDENCE:
                        return unknown(["reachability evidence limit exceeded"])
                    edges.append((src, dst, arm))
                elif src not in seen:
                    seen.add(src)
                    work.append(src)
    evidence = [dict(file=analysis.file, role="guard", block=src, successor=dst,
                     excludedArm=arm, **position(ir.nodes[src])) for src, dst, arm in sorted(edges)]
    # Include locations behind the condition without evaluating any operand
    # again or disclosing the values themselves.
    origins = set()
    for src, _, _ in edges:
        test = analysis.observed[src].get(ir.nodes[src])
        if test is not None:
            origins.update(test.steps)
        if len(origins) + len(evidence) > MAX_EVIDENCE:
            return unknown(["reachability evidence limit exceeded"])
    evidence.extend(dict(file=s.file, role=s.role, **position(s.node)) for s in sorted(
        origins, key=lambda s: (s.file, s.node.start_byte, s.node.end_byte, s.role)))
    result = dict(complete=True, reasons=[], kind="block-reachability",
                  scope="unit" if whole else "block", selectedBlocks=selected,
                  reachedBlocks=reached, excludedBlocks=excluded, evidence=evidence)
    if not whole:
        if reached and analysis.opaque and resolver is not None:
            from .completion import exclude
            if proof := exclude(analysis, node, resolver):
                return proof
        result["mayReach"] = bool(reached)
        result["expressionObserved"] = any(node in analysis.observed[i] for i in reached)
    return result
