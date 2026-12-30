"""Conditional transfer on fixed sources using public Inspector observations."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from .contract_cases import NAMES, SELECTORS, digest, encoded, freeze, population, require, source_id
from .contract_judge import grade, tally


FROZEN = "57b9c4c46e5dea158958848b95a16ae05dd78eb8e5961894e100982d933f4f85"


def unique(questions):
    sources = {}
    for q in questions:
        for part in q["parts"]:
            require(sources.setdefault(source_id(part), part) == part, "inconsistent source requests")
    return sources


def manifest():
    from . import classroom_positions

    questions, labels = freeze()
    inputs = population(questions)
    rows = unique(questions)
    result = dict(questions=digest(questions), labels=digest(labels),
                **classroom_positions.inventory(inputs, SELECTORS),
                parts=sum(len(q["parts"]) for q in questions), count=len(questions),
                classes=Counter(str(v["cwe"]) for v in labels),
                positive=sum(v["changed"] is True for v in labels), negative=sum(v["changed"] is False for v in labels),
                guards=sum(v["changed"] is None for v in labels),
                selections=Counter(r["role"] for p in rows.values() for r in p["requests"]))
    require(digest(result) == FROZEN, "changed contract panel")
    return result


def collect(inputs):
    from . import classroom_positions
    return classroom_positions.collect(inputs, SELECTORS)


def _place(n):
    return dict(line=n.start_point.row + 1, byteOffset=dict(start=n.start_byte, end=n.end_byte))


def _request(view, file, request):
    where, role = request["site"]["byteOffset"], request["role"]
    node = view.evaluator.exact_node(file, **where)
    if node is None:
        return dict(unavailable="no exact public node")

    def literal(n):
        return view.at(file, n.start_byte, n.end_byte, facts="value")

    if role == "call":
        state = view.at(file, **where, facts="state")
        args = node.child_by_field_name("arguments")
        if args is None or args.named_child_count > 3:
            return dict(unavailable="ordinary arguments required", state=state)
        return dict(state=state, arguments=[literal(arg) for arg in args.named_children])
    if role == "return":
        if node.type != "return_statement" or node.named_child_count != 1:
            return dict(unavailable="ordinary return required")
        out = dict(literal=literal(node.named_child(0)))
        if "contract" in request:
            out["visit"] = view.assess(file, **where, fact="guarded_events", contract=request["contract"])
        return out
    if role == "field":
        binding = view.at(file, **where, facts="class_state")
        sync = any(m.type == "synchronized" for c in node.named_children if c.type == "modifiers"
                   for m in c.children)
        result = dict(binding=binding, synchronized=sync)
        fields = binding["facts"]["class_state"].get("fields", [])
        if len(fields) == 1 and fields[0].get("initializer"):
            result["initializer"] = view.at(file, **fields[0]["initializer"]["byteOffset"], facts="value")
        return result

    syntax = view.at(file, **where, facts="syntax")
    op = node.child_by_field_name("operator")
    left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
    if node.type != "assignment_expression" or not (op and left and right):
        return dict(unavailable="ordinary assignment required", syntax=syntax)
    target = left.child_by_field_name("field") if left.type == "field_access" else left
    if not target or target.type != "identifier" or right.type != "decimal_integer_literal":
        return dict(unavailable="simple field and literal required", syntax=syntax)
    stmt, body = node.parent, node.parent.parent
    steps = [r.type for r in body.named_children]
    one = (stmt.type == "expression_statement" and body.type == "block"
           and body.parent.type == "method_declaration"
           and steps in (["expression_statement"], ["local_variable_declaration", "expression_statement"]))
    return dict(syntax=syntax, operator=op.type, operatorSite=_place(op),
                target=_place(target), rhs=literal(right), oneStep=one)


def _observe(questions, reverse):
    from jstring import Inspector

    answers, repeat, costs = {}, [], Counter()
    parts = list(unique(questions).items())
    for uid, part in reversed(parts) if reverse else parts:
        start = perf_counter_ns()
        view = Inspector({part["file"]: part["source"]})
        costs["viewsNs"] += perf_counter_ns() - start
        requests = part["requests"]
        items = [None] * len(requests)
        for i in reversed(range(len(requests))) if reverse else range(len(requests)):
            req = requests[i]
            start = perf_counter_ns()
            first = _request(view, part["file"], req)
            costs[req["role"] + "Ns"] += perf_counter_ns() - start
            items[i] = first
            start = perf_counter_ns()
            second = _request(view, part["file"], req)
            costs["immediateNs"] += perf_counter_ns() - start
            if first != second:
                repeat.append(dict(id=uid, selection=i, second=second))
        answers[uid] = items
    return answers, repeat, costs


def observe(questions, reverse=False):
    responses, changed, _ = _observe(questions, reverse)
    require(not changed, "unstable immediate replies")
    return responses


def _save(directory, key, data):
    if directory is not None:
        with (directory / (key + ".json")).open("xb") as f:
            f.write(encoded(data))


def lock(out):
    from . import classroom_positions

    directory = Path(out)
    directory.mkdir(parents=True, exist_ok=False)
    q, y = freeze()
    for key, data in (("questions", q), ("labels", y), ("inputs", population(q)), ("manifest", manifest())):
        _save(directory, key, data)
    (directory / "anchors.yml").write_bytes(classroom_positions.render(SELECTORS))
    return manifest()


def run(out=None):
    from evaluation.cwe.replay import engine_digest

    if out is not None:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=False)
    registration = manifest()
    _save(out, "manifest", registration)
    q, _ = freeze()
    start = perf_counter_ns()
    hits = collect(population(q))
    timing = dict(transportNs=perf_counter_ns() - start)
    _save(out, "hits", hits)
    first, repeats, timing["forward"] = _observe(q, False)
    _save(out, "first", first)
    reverse, reverse_repeats, timing["reverse"] = _observe(q, True)
    _save(out, "reverse", reverse)
    stability = dict(immediate=repeats, reverseImmediate=reverse_repeats,
                     reversed=sorted(k for k in first if first[k] != reverse[k]))
    _save(out, "stability", stability)
    start = perf_counter_ns()
    additions, report = tally(first, hits)
    require(tally(reverse, hits) == (additions, report) or stability["reversed"], "unstable tally")
    timing["scoreNs"] = perf_counter_ns() - start
    result = dict(manifest=registration, engine=engine_digest(), stability=stability, report=report,
                  additions=additions if not any(stability.values()) else [])
    _save(out, "report", result)
    _save(out, "timings", timing)
    return dict(result, first=first, hits=hits)


def verify(directory):
    def get(name):
        return json.loads((Path(directory) / (name + ".json")).read_bytes())
    original, first, reverse = get("report"), get("first"), get("reverse")
    hits, stability = get("hits"), get("stability")
    require(first == reverse and not any(stability.values()) and stability == original["stability"], "unstable records")
    require(original["manifest"] == get("manifest") == manifest(), "change in inputs, labels or selection")
    require(tally(first, hits) == tally(reverse, hits) == (original["additions"], original["report"]),
            "different grades")
    return dict(report=digest(original), engine=original["engine"], anchors=digest(hits), answers=digest(first))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", choices=("freeze", "run", "verify"))
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    if args.task == "freeze":
        data = lock(args.directory)
    elif args.task == "verify":
        data = verify(args.directory)
    else:
        result = run(args.directory)
        data = dict(engine=result["engine"], grades=result["report"]["grades"],
                    transport=result["report"]["transport"]["totals"], pairs=len(result["additions"]))
    print(encoded(data).decode().strip())


if __name__ == "__main__":
    main()
