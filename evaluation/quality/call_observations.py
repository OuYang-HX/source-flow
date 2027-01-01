"""Batch complete-call observations in one AST locator pass per frozen panel."""
from __future__ import annotations

from collections import Counter
from time import perf_counter_ns

from jstring import Inspector, Request
from . import finite_positions, operands_probe
from .replay import _check

RULES = operands_probe._rules("motif")
SELECTOR = finite_positions.render(RULES)


def label(c):
    return "call-" + c["file"].rsplit(".", 1)[1]


def population(rows):
    files = {}
    for i, (key, c) in enumerate(rows.items()):
        rule = label(c)
        ext = rule[5:]
        files[f"Page{i}.{ext}"] = (key, c["source"], [[rule, c["start"], c["end"]]])
    return files


def account(rows, packet):
    summary, reached = finite_positions.account(population(rows), RULES, packet["hits"])
    _check(reached == packet["answers"].keys(), "missing or extra decisions")
    return summary


def collect(rows):
    files = population(rows)
    hits = finite_positions.collect(files, RULES)
    _, reached = finite_positions.account(files, RULES, hits)
    samples = []
    answers = {}
    for i in range(3):
        replies = {}
        start = perf_counter_ns()
        for k, c in rows.items():
            if k in reached:
                req = Request(c["file"], c["start"], c["end"], c["fact"], c["options"])
                replies[k] = Inspector({c["file"]: c["source"]}).decide(req).to_dict()
        samples.append(perf_counter_ns() - start)
        if i:
            _check(replies == answers, "changed decisions or evidence")
        answers = replies
    return dict(hits=hits, answers=answers), samples


def layer(scores, rows, models):
    for model, cwe in models.items():
        for lang, groups in sorted(scores[model]["cells"].items()):
            totals = sum(groups.values(), Counter())
            group = [c for c in rows.values() if c["language"] == lang and c["model"] == model]
            example = group[0]
            _check(all(c["options"] == example["options"] for c in group), "different assumptions")
            rule = label(example)
            yield dict(cwe=cwe, language=lang, previous="open", fact=example["fact"],
                       rule=rule, kind=RULES[rule], selector="calls.yml", raw="replies.json.gz",
                       contract=example["options"], inputs=totals["inputs"],
                       positive=totals["tp"] + totals["fn"], negative=totals["tn"] + totals["fp"],
                       exact=totals["exact"], unknown=totals["unknown"], wrong=totals["wrong"],
                       missed=totals["fn"], retained=totals["fp"], missing=totals["missing"],
                       guards=totals["guards"], guardFailures=totals["guardFailures"])
