"""Measure actual context output on fresh questions and previously located argument sites."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import atlas, branch_probe, input_choice_cases as choices, measure_study, passage_study as passage
from .replay import _check
from .scaling import HERE, digest, read

NAME = "argument-inputs"
ROOT = HERE / "results" / "input_queue"
OLD = {
    "border": "4df36269b4186bcc9e10de7b85f60c4cd33616078791e24cf11397bd55b902b6",
    "charcoal": "01a551403cbdc0c1f48c203169722a8e3a16cd7ea16a6a38aed7559a5a5692e0",
    "passage": "3a1a1bf3517c38ffd2dded88ee3d66e97b2195426d506c5355497909dc849178",
    "stencil": "2d58e3235e683fe26f69452eacd07e2511fc6efa9618a371c533997154f9907b",
    "motif": "21f9bbb5dd74aebb3a0acf9c596d7249a8b4d84de12665ded9c11476b99462e1",
}
PROBE = passage.SOURCE
RULE = PROBE.selectors("motif")["motif.yml"]
MODES = {"arithmetic": PROBE.OPTIONS["motif"][-1], "references": passage.MODELS["after"]}


def cases(name):
    if name == "choices":
        data = choices.cases()
    elif name == "motif":
        data = PROBE.boards(name)
    else:
        return passage._cases(name)
    rows = {c["id"]: c for c in data}
    _check(len(rows) == len(data) == (160 if name == "choices" else 300), "changed case count")
    return rows


def register():
    return dict(cases=atlas._hash(cases("choices")), history=OLD, contracts=MODES,
                rule=sha256(RULE).hexdigest(), scripts={p.name: digest(p) for p in
                (Path(__file__), Path(choices.__file__), Path(PROBE.__file__), Path(passage.__file__))})


def _old(name):
    folder = passage.previous.ROOT if name == "motif" else passage.ROOT
    return branch_probe.load(folder / (name + ".json.gz"), OLD[name])


def _review(c, contract):
    file, start, end = c["file"], c["start"], c["end"]
    raw = c["source"].encode()
    site = dict(text=raw[start:end].decode(), range=dict(byteOffset=dict(start=start, end=end)))
    row = dict(site, file=file, ruleId="drawing-argument", metaVariables=dict(single={"X": site}))
    return review(None, {file: raw}, [row], facts="argument_sources", captures="X", contract=contract)


def collect(name):
    rows = cases(name)
    anchors = (PROBE.points("motif", list(rows.values()), os.environ.get("AST_GREP", "ast-grep"))
               if name == "choices" else _old(name)["anchors"])
    answers, analysis, plain, question = {}, 0, 0, 0
    option = MODES["arithmetic" if name in ("choices", "motif") else "references"]
    for key, row in rows.items():
        if not PROBE.located("motif", row, anchors):
            continue
        begin = perf_counter_ns()
        report = _review(row, option)
        middle = perf_counter_ns()
        full = context_json(report)
        start = perf_counter_ns()
        page = context_json(report, queue=NAME)
        finish = perf_counter_ns()
        analysis += middle - begin
        plain += start - middle
        question += finish - start
        answers[key] = dict(report=report, plain=len(full), filtered=len(page), queue=json.loads(page)["queue"])
    return dict(anchors=anchors, answers=answers), dict(analysisNs=analysis, ordinaryNs=plain, queueNs=question)


def score(name, packet):
    rows = cases(name)
    anchors, answers = packet["anchors"], packet["answers"]
    _check(set(rows) == set(anchors) and set(answers) ==
           {k for k, v in rows.items() if PROBE.located("motif", v, anchors)}, "different selection")
    history = None if name == "choices" else _old(name)
    if history:
        _check(anchors == history["anchors"] and answers.keys() == history["answers"].keys(),
               "different historical sites")

    def rate(key, c):
        regular = c["group"] == "regular"
        keep = c["expected"] != ("defer" if name == "choices" else "literal-only")
        out = Counter(inputs=1, positions=len(anchors[key]), missing=int(key not in answers))
        out["regular" if regular else "guards"] += 1
        if key in answers:
            saved = answers[key]
            report, queue = saved["report"], saved["queue"]
            original = context_json(report)
            filtered = context_json(report, queue=NAME)
            a, b = json.loads(original), json.loads(filtered)
            selected = bool(b["items"])
            _check(len(original) == saved["plain"] and len(filtered) == saved["filtered"] and
                   a["summary"] == b["summary"] == report["summary"] and b["queue"] == queue and
                   queue["pending"] == len(a["items"]) == report["summary"]["needsReview"] == 1 and
                   queue["selected"] == int(selected) and queue["deferred"] == int(not selected)
                   and (not selected or a["items"] == b["items"]) and not a["omitted"] and not b["omitted"],
                   "unexpected output or changed original vote")
            side = report["items"][0]["after"]
            _check(side["byteOffset"] == {k: c[k] for k in ("start", "end")}, "wrong argument")
            fact = side["facts"]["argument_sources"]
            summary = not (fact["complete"] and fact.get("comparison") == "literal-only")
            if history:
                old = history["answers"][key]
                prior = old[-1] if name == "motif" else old["after"]
                old_fact = (prior.get("answer") or {}).get("facts", {}).get("argument_sources")
                out["drift"] += int(bool(old_fact and old_fact["complete"]) != fact["complete"] or
                                    (fact["complete"] and old_fact != fact))
            out.update(plainBytes=len(original), queueBytes=len(filtered),
                       nonemptyBytes=len(filtered) if selected else 0)
            out.update({"kept_" + k: v for k, v in queue["retainedByReason"].items()})
            if regular:
                out["unknown"] += int(not fact["complete"])
        else:
            summary = selected = False
        for arm, sent in (("locator", key in answers), ("summary", summary), ("queue", selected)):
            out[arm + "_selected"] += int(sent)
            if regular:
                out[arm + "_" + measure_study._matrix(keep, sent)] += 1
            else:
                out[arm + "_guardFailures"] += int(not sent)
        out["lost"] += int(summary and not selected)
        return out

    return measure_study._summarize(rows, rate)


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    checks = dict(engine=engine_digest(), registration=register(), panels={})
    (folder / "arguments.yml").write_bytes(RULE)
    for name in ("choices", *OLD):
        packet, times = collect(name)
        scores = score(name, packet)
        checks["panels"][name] = dict(raw=branch_probe.save(folder / (name + ".json.gz"), packet),
                                      scores=atlas._hash(scores), **times)
        print(name, dict(scores["total"]))
    atlas._save(folder / "checks.json", checks)


def observations(folder=ROOT):
    checks = read(folder / "checks.json")
    _check(checks["registration"] == register() and (folder / "arguments.yml").read_bytes() == RULE,
           "changed questions or selector")
    data = {}
    for name in ("choices", *OLD):
        info = checks["panels"][name]
        answers = branch_probe.load(folder / (name + ".json.gz"), info["raw"])
        result = data[name] = score(name, answers)
        _check(atlas._hash(result) == info["scores"], "different grading")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
