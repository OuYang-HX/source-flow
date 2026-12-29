"""Differential check of the first padding write in 324 generated UI functions.

Run from the repository root with python -B -m evaluation.quality.read_paths
or add --baseline for just the original IR and reaching-definition facts.
The command writes JSON to stdout and exits nonzero on disagreement.

All input fragments and their control edges are authored here. No fixture is
executed. Each test takes either arm of each guard independently, even when
the same parameter occurs twice. These are syntactic path labels for direct
reads in a pure subset of JavaScript. They do not measure path feasibility,
call effects, aliasing, exception handling or usefulness of the value.

The backward transfers follow EPFL's live variables and very busy expressions
notes, sections 3, 5 and 6 of https://cs420.epfl.ch/archive/20/c/06_dataflow.html
Both predicates here start false, including the universal one. This checks
eventual reading on infinite paths too. A loop cannot prove its own progress.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from time import perf_counter_ns

from jstring import Inspector

# Edges contract steps without a read or overwrite of pad. "again" revisits
# this fragment. A break goes to the tail, while a continue repeats the test.
# In the do loop a non-breaking path overwrites before checking its condition.
ARMS = (
    ("", ("tail",)),
    ("pad=2;", ("overwrite",)),
    ("return 0;", ("exit",)),
    ("return pad;", ("read",)),
    ("{let margin=pad;}", ("read",)),
    ("if(wide) pad=3;", ("overwrite", "tail")),
    ("while(wide){}", ("again", "tail")),
    ("while(wide){if(wide) break; continue;}", ("tail", "again")),
    ("do{if(wide)break;pad=4;}while(wide);", ("tail", "overwrite")),
)
TAILS = (
    ("return pad;", ("read",)),
    ("return 0;", ("exit",)),
    ("if(wide) return pad;", ("read", "exit")),
    ("for(;;){}", ("again",)),
)


def solve(edges, start, reads, kills):
    """Synchronous least fixed points, independently of the engine's DFS."""
    def least(join):
        marked = set(reads)
        while True:
            added = {i for i, targets in edges.items() if targets and i not in kills
                     and i not in marked and join(t in marked for t in targets)}
            if not added:
                return start in marked
            marked.update(added)

    return "must" if least(all) else "may" if least(any) else "never"


def fixture(yes, no, tail):
    """Produce the source and its label without parsing the source."""
    a, b, c = ARMS[yes], ARMS[no], TAILS[tail]
    source = f"function layout(wide){{let pad=1; if(wide){{{a[0]}}}else{{{b[0]}}} {c[0]}}}"
    edges = {"start": ("yes", "no")}
    for name, (_, targets) in (("yes", a), ("no", b), ("tail", c)):
        edges[name] = tuple(name if t == "again" else t for t in targets)
    return source, solve(edges, "start", {"read"}, {"overwrite", "exit"})


def ir_status(ir, offset):
    """Cross-check lowering separately. The selected bind occupies its own block."""
    if not ir["complete"]:
        return "unknown"
    slot, = [i for i, item in enumerate(ir["slots"]) if item["byteOffset"] == offset]
    block, = ir["selectedBlocks"]
    edges = defaultdict(list)
    for edge in ir["edges"]:
        edges[edge["from"]].append(edge["to"])
    reads, kills = set(), set()
    for ins in ir["instructions"]:
        b = ins["block"]
        if b in reads or b in kills:
            continue
        if slot in ins["reads"]:
            reads.add(b)
        elif ins.get("slot") == slot:
            kills.add(b)
    if block not in kills:
        raise ValueError("expected a direct initial write")
    start, = edges[block]
    return solve(edges, start, reads, kills)


def run(*, baseline=False):
    digest, labels, observed = sha256(), Counter(), Counter()
    differences = []
    cold = warm = possible = 0
    for case in product(range(len(ARMS)), range(len(ARMS)), range(len(TAILS))):
        source, expected = fixture(*case)
        labels[expected] += 1
        digest.update((source + "\n").encode())
        start = source.index("pad=1")
        offset = dict(start=start, end=start + 3)
        view = Inspector({"layout.js": source})
        args = ("layout.js", start, start + 3)
        failures = {}
        if not baseline:
            before = perf_counter_ns()
            first = view.at(*args, facts="obligations")["facts"]["obligations"]
            mid = perf_counter_ns()
            again = view.at(*args, facts="obligations")["facts"]["obligations"]
            after = perf_counter_ns()
            cold += mid - before
            warm += after - mid
            status = first.get("status", "unknown") if first["complete"] else "unknown"
            observed[status] += 1
            if status != expected:
                failures["observed"] = status
            if first != again:
                failures["repeatChanged"] = True
        facts = view.at(*args, facts=("ir", "reaching"))["facts"]
        lowered = ir_status(facts["ir"], offset)
        if lowered != expected:
            failures["irStatus"] = lowered
        reaching = facts["reaching"]
        may_read = bool(reaching["reachedUses"]) if reaching["complete"] else None
        possible += int(may_read is True)
        if may_read != (expected != "never"):
            failures["possibleRead"] = may_read
        if failures:
            differences.append(dict(case=case, expected=expected, **failures))
    result = dict(schema=1, sourceSha256=digest.hexdigest(), cases=labels.total(),
                  oracle=labels, possibleReads=possible, differences=differences)
    if not baseline:
        result.update(observed=observed, coldMs=cold / 1e6, warmMs=warm / 1e6)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true", help="check only IR and reaching facts")
    report = run(baseline=parser.parse_args().baseline)
    print(json.dumps(report, indent=2, sort_keys=True))
    if report["cases"] != 324 or report["differences"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
