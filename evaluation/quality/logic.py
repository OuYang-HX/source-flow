"""Recount the original Boolean registration, locator and complete candidate queue."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from evaluation.cwe.replay import engine_digest
from . import boolean_locator as locator, boolean_transfer as trial, joins, scaling
from .replay import _check, _json


ROOT = joins.ROOT.parent / "logic"
ENGINE = "f3637473b34b8783fd558cb16a616957e096262e3f9ef5084385326ff596fe03"
RAW = {
    "forward": "62334a60ab775cd2e6527522336fb98bc2d14367e60ee11718501de55d84d778",
    "reverse": "2067930ae9479b43c6aff25e7620551155e4b56829da4389b6a728056ba1abdc",
    "hits": "9c93af8d00766f6439215b3654fb11836872cbf35d185905d2fcbd379257bf6a",
    "candidate": "f1c362e5047dfcc8d3fe920a90bca86e19e1a6dc8651d3d35f139cb4e30cb63a",
}


def _load(key):
    raw = gzip.decompress((ROOT/(key+".json.gz")).read_bytes())
    _check(sha256(raw).hexdigest() == RAW[key], "altered classroom stream " + key)
    return json.loads(raw)


def _key(q):
    return q["id"] + "/" + q["file"]


def locate(rows, binary):
    files = {_key(q): q["source"] for q in rows}
    _check(len(files) == len(rows), "duplicate classroom key")
    version = subprocess.check_output([binary, "--version"], text=True).strip()
    _check(version == "ast-grep 0.51.4", "locator version mismatch")
    return locator.scan(files, binary)


def collect(rows, anchors):
    """Evaluate every emitted interval. No reference answer participates in selection."""
    from jstring import Inspector
    for q in rows:
        file = q["file"]
        view = Inspector({file: q["source"]})
        for a in anchors[_key(q)]:
            span = [a["start"], a["end"]]
            try:
                answer = view.assess(file, *span, fact=trial.FACT, contract=q["contract"])
            except ValueError:
                answer = {"error": "ValueError"}
            yield dict(id=q["id"], span=span, answer=answer)


def classification(answer):
    if "error" in answer:
        return "exception"
    result = answer["facts"][trial.FACT]
    if not result["complete"]:
        return "unresolved"
    verdict = result["verdict"]
    _check(verdict in ("always-true", "always-false", "always-null", "mixed"), "bad verdict")
    return verdict


def _audit_record(q, anchor, item):
    span = [anchor["start"], anchor["end"]]
    a, b = span
    source = q["source"].encode()
    left, right = anchor["anchor_start"], anchor["anchor_end"]
    _check(all(type(i) is int for i in (a, b, left, right)) and
           0 <= left <= a < b <= right <= len(source) and
           source[a:b].decode() and source[left:right].decode() and
           item["id"] == q["id"] and item["span"] == span and
           anchor["rule"] == "drawing-boolean-" + locator.LANG[q["language"]], "candidate mismatch")
    ans = item["answer"]
    if "error" in ans:
        _check(ans == {"error": "ValueError"}, "uncategorized collector error")
        return
    _check(ans["file"] == q["file"] and ans["byteOffset"] == dict(start=a, end=b), "misplaced answer")
    fact = ans["facts"][trial.FACT]
    inputs = q["contract"]["inputs"]
    if not fact["complete"]:
        _check(fact["reasons"] and not fact["evidence"] and fact["verdict"] == "unknown" and
               all(fact[k] is None for k in ("counts", "essential", "witnesses")), "partial result")
        return
    _check(fact["evidence"] and not fact["reasons"], "missing Boolean evidence")
    for e in fact["evidence"]:
        start, end = (e["byteOffset"][k] for k in ("start", "end"))
        index = e["index"]
        _check(type(index) is int and 0 <= index < len(inputs) and
               e["file"] == q["file"] and e["line"] == source[:start].count(b"\n") + 1 and
               source[start:end] == inputs[index]["name"].encode(), "different input occurrence")
        if e["role"] == "parameter":
            _check(0 <= start < end <= a, "expected a declaration before the expression")
        else:
            _check(a <= start < end <= b and e["role"] in ("column", "read"), "invalid input use")


def grade(rows, runs, anchors, candidates):
    """One site per problem. Keep unlabelled, failed and rejected outputs in the ledger."""
    _check(set(anchors) == {_key(q) for q in rows}, "locator did not account for every file")
    by_item = {(r["id"], *r["span"]): r for r in candidates}
    _check(len(by_item) == len(candidates), "duplicate candidate")
    events, transitions = Counter(), Counter()
    by_lang, failures = defaultdict(Counter), []
    for q, direct in zip(rows, runs[0]["entries"], strict=True):
        _check(q["id"] == direct["id"], "different question order")
        expected = q["expected"]
        label = ("guard" if not expected["complete"] else
                 "mixed" if expected["verdict"] == "mixed" else "constant")
        answer = direct["replies"][0]
        if not trial.matches(q, answer):
            failures.append(dict(id=q["id"], group=q["group"], language=q["language"],
                                 label=label, actual=classification(answer),
                                 reasons=answer.get("facts", {}).get(trial.FACT, {}).get("reasons", [])))
        found = False
        for a in anchors[_key(q)]:
            k = (q["id"], a["start"], a["end"])
            item = by_item.pop(k)
            _audit_record(q, a, item)
            state = classification(item["answer"])
            decision = "drop" if state == "mixed" else "keep"
            events[state] += 1
            if item["span"] == [q["byteOffset"][key] for key in ("start", "end")]:
                _check(not found and trial.encode(item["answer"]) == trial.encode(answer),
                       "candidate order changed an answer")
                found = True
                key = label + "/" + decision
            else:
                key = "unlabelled/" + decision
            transitions[key] += 1
            by_lang[q["language"]][key] += 1
        if not found:
            transitions[label+"/miss"] += 1
            by_lang[q["language"]][label+"/miss"] += 1
    _check(not by_item and sum(events.values()) == len(candidates), "unaccounted interval")
    return dict(sites=len(rows), raw=len(candidates), states=events, queue=transitions,
                languages=dict(by_lang), failures=failures, kept=len(candidates)-events["mixed"])


def verify(*, live=False, binary=None):
    runs = [_load(name) for name in ("forward", "reverse")]
    score = trial.score(ENGINE, runs)
    _check(score == scaling.read(ROOT/"score.json"), "changed initial score")
    rows, anchors, candidates = trial.panel(), _load("hits"), _load("candidate")
    metrics = grade(rows, runs, anchors, candidates)
    _check(len(metrics["failures"]) == score["errors"]["incorrect"] and not score["errors"].get("unstable"),
           "unstable direct measurements")
    if binary:
        _check(trial.digest(locate(rows, binary)) == RAW["hits"], "different Boolean scan")
    if live:
        _check(trial.digest(list(collect(rows, anchors))) == RAW["candidate"], "different candidate answers")
        for reverse in (False, True):
            fresh = trial.capture(engine_digest(), reverse)
            for initial, current in zip(runs[reverse]["entries"], fresh["entries"], strict=True):
                fields = ("id", "replies", "after")
                _check(all(trial.encode(initial[k]) == trial.encode(current[k]) for k in fields),
                       "different direct answer")
    return dict(registered=score, comparison=metrics)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--scanner")
    args = cli.parse_args()
    print(_json(verify(live=args.live, binary=args.scanner)).decode().strip())
