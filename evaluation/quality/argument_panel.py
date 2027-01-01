"""One locator pass and one paired timing protocol for whole-argument questions."""
from __future__ import annotations

import json
import os
from time import perf_counter_ns

from jstring.review import review
from jstring.review_context import context_json
from . import input_queue_study as source
from .replay import _check

PROBE = source.PROBE
RULE = source.RULE


def report(c, options):
    file, start, end = (c[k] for k in ("file", "start", "end"))
    raw = c["source"].encode()
    site = dict(text=raw[start:end].decode(), range=dict(byteOffset=dict(start=start, end=end)))
    row = dict(site, file=file, ruleId="drawing-argument", metaVariables=dict(single={"X": site}))
    return review(None, {file: raw}, [row], facts="argument_sources", captures="X", contract=options,
                  include_values=True)


def collect(rows, baseline, candidate, question):
    hits = PROBE.points("motif", list(rows.values()), os.environ.get("AST_GREP", "ast-grep"))
    selected = {k: v for k, v in rows.items() if PROBE.located("motif", v, hits)}
    timings = {"baseline": [], "candidate": []}
    answers = {}
    for i in range(3):
        for name in (reversed(timings) if i % 2 else timings):
            total = 0
            for key, c in selected.items():
                options = (candidate if name == "candidate" else baseline)(c)
                begin = perf_counter_ns()
                reply = report(c, options)
                total += perf_counter_ns() - begin
                if name == "candidate":
                    if i == 0:
                        queue = json.loads(context_json(reply, queue=question))["queue"]
                        answers[key] = dict(report=reply, queue=queue)
                    else:
                        _check(reply == answers[key]["report"], "unstable full record")
            timings[name].append(total)
    return dict(anchors=hits, answers=answers), timings


def verified(rows, packet, question):
    hits, saved = packet["anchors"], packet["answers"]
    _check(rows.keys() == hits.keys() and saved.keys() ==
           {k for k, v in rows.items() if PROBE.located("motif", v, hits)}, "different denominator")
    result = {}
    for key, record in saved.items():
        reply, c = record["report"], rows[key]
        ordinary = context_json(reply)
        filtered = context_json(reply, queue=question)
        a, b = json.loads(ordinary), json.loads(filtered)
        keep = bool(b["items"])
        queue = b["queue"]
        _check(not a["omitted"] and not b["omitted"] and a["summary"] == b["summary"] == reply["summary"]
               and reply["summary"]["needsReview"] == len(a["items"]) == queue["pending"] == 1
               and queue == record["queue"] and queue["selected"] == int(keep)
               and queue["deferred"] == int(not keep) and (not keep or a["items"] == b["items"]),
               "changed retention or changed review")
        side = reply["items"][0]["after"]
        _check(side["byteOffset"] == {k: c[k] for k in ("start", "end")}, "wrong selected argument")
        result[key] = side["facts"]["argument_sources"], keep, len(ordinary), len(filtered)
    return result


def layer_cells(scores, cwe, options, previous, rule_file="arguments.yml", raw="replies.json.gz"):
    from collections import Counter
    for lang, split in sorted(scores["cells"].items()):
        total = Counter()
        for group in split.values():
            total.update(group)
        ext, = {r["file"].rsplit(".", 1)[1] for r in options.values() if r["language"] == lang}
        kind = {"java": "method_invocation", "python": "call"}.get(lang, "call_expression")
        rule = "call-" + ext
        _check(("id: " + rule + "\n").encode() in RULE, "unknown syntax selector")
        contract = {r["split"]: r["contract"] for r in options.values() if r["language"] == lang}
        _check(all(contract[r["split"]] == r["contract"] for r in options.values() if r["language"] == lang),
               "different contracts in one split")
        yield dict(cwe=cwe, language=lang, previous=previous(lang), fact="argument_sources",
                   contract=contract, rule=rule, kind=kind, selector=rule_file, raw=raw,
                   inputs=total["inputs"], positive=total["tp"] + total["fn"],
                   negative=total["tn"] + total["fp"], exact=total["exact"], unknown=total["unknown"],
                   wrong=total["wrong"], missed=total["fn"], retained=total["fp"],
                   missing=total["missing"], guards=total["guards"], guardFailures=total["guardFailures"])
