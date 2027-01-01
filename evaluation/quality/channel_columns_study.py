"""Positional SQL permissions and a replay of the original SQL entry masks."""
import argparse
from collections import Counter
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, column_pass_cases, finite_positions as positions, measure_study as metric
from . import (channel_columns_cases, channel_map_cases, channel_map_study, column_pass_study as previous,
               question_panel, record_panel)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "channel_columns"
QUEUE, MODELS = channel_map_study.QUEUE, channel_map_study.MODELS
RULE = "projection-sql"
RULES = {RULE: "statement"}
SELECTOR = positions.render(RULES)


def tasks():
    rows = {}
    for c in channel_columns_cases.cases():
        opts = {k: c[k] for k in ("entry", "allow", "baseline")}
        opts["selection"] = "columns"
        rows[c["id"]] = dict(c, argStart=c["start"], argEnd=c["end"], options=opts, fact="argument_policy")
    _check(len(rows) == len({c["source"] for c in rows.values()}) == 36, "changed SQL roster")
    _check(Counter(c["model"] for c in rows.values()) == dict.fromkeys(MODELS, 12), "changed denominator")
    return rows


def population(rows):
    return {f"Sketch{i}.sql": (k, c["source"], [[RULE, c["start"], c["end"]]])
            for i, (k, c) in enumerate(rows.items())}


def register():
    scripts = (column_pass_cases, positions, question_panel, metric, channel_columns_cases, channel_map_cases,
               channel_map_study, previous, record_panel)
    paths = [Path(__file__), *(Path(m.__file__) for m in scripts)]
    return dict(scripts={p.name: digest(p) for p in paths}, cases=atlas._hash(tasks()),
                selector=positions.inventory(population(tasks()), RULES), models=MODELS,
                original=digest(previous.ROOT / 'checks.json'))


def score(packet):
    rows = tasks()
    scan, reached = positions.account(population(rows), RULES, packet["hits"])
    _check(packet["answers"].keys() == reached, "missing or extra decisions")

    def rate(k, c):
        regular, positive = c["group"] == "regular", c["expected"] == "present"
        counts = Counter(inputs=1, missing=int(k not in reached))
        counts["regular" if regular else "guards"] += 1
        actual, exact, sent = None, False, False
        if k in reached:
            f, sent, size = question_panel.check_page(packet["answers"][k], c, QUEUE)
            counts.update(size)
            actual = f["comparison"]
            status = f["status"]
            _check(status in ("solved", "unsupported", "exhausted") and
                   f["complete"] == (status == "solved") == (actual != "unknown"), "inconsistent decision")
            counts[status] += 1
            if f["complete"]:
                exact = (f["selection"] == "columns" and actual == c["expected"]
                         and channel_map_study._witness(c, f))
        counts["selected"] += int(sent)
        if regular:
            counts[metric._matrix(positive, sent)] += 1
            counts["locate_" + metric._matrix(positive, k in reached)] += 1
            counts["unknown" if actual in (None, "unknown") else "exact" if exact else "wrong"] += 1
        else:
            counts["guardFailures"] += int(actual != "unknown" or not sent)
        return counts

    return dict(scan=scan, **{m: metric._summarize({k: c for k, c in rows.items() if c["model"] == m}, rate)
                              for m in MODELS})


def layer(scores):
    rows = []
    cases = tasks()
    for model, number in MODELS.items():
        totals = scores[model]["total"]
        sample = next(c for c in cases.values() if c["model"] == model)
        rows.append(dict(cwe=number, language="sql", previous="open", fact=sample["fact"],
                         rule=RULE, kind=RULES[RULE], selector="columns.yml", raw="replies.json.gz",
                         contract=sample["options"], inputs=totals["inputs"],
                         positive=totals["tp"]+totals["fn"], negative=totals["tn"]+totals["fp"],
                         exact=totals["exact"], unknown=totals["unknown"], wrong=totals["wrong"],
                         missed=totals["fn"], retained=totals["fp"], missing=totals["missing"],
                         guards=totals["guards"], guardFailures=totals["guardFailures"]))
    return _json(rows)


def capture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "columns.yml").write_bytes(SELECTOR)
    rows = tasks()
    packet, times = record_panel.collect(rows, population(rows), RULES, QUEUE)
    old = previous.tasks()
    rerun, extra = record_panel.collect(old, previous.population(old), previous.RULES, previous.QUEUE,
                                        reuse=(previous, previous.population))
    delta = dict(timesNs=extra, raw=branch_probe.save(folder / 'prior.json.gz', rerun),
                 scores=atlas._hash(previous.score(rerun)))
    scores = score(packet)
    atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times, prior=delta,
                raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
    (folder / "layer.json").write_bytes(layer(scores))
    for model in MODELS:
        print(model, dict(scores[model]["total"]))


def recheck(folder=ROOT):
    delta = read(folder / "checks.json")["prior"]
    packet = branch_probe.load(folder / "prior.json.gz", delta["raw"])
    original = previous.observations()
    before = read(previous.ROOT / "checks.json")
    old = branch_probe.load(previous.ROOT / "replies.json.gz", before["raw"])
    _check(packet["hits"] == old["hits"], "changed prior hits")
    after = previous.score(packet)
    _check(atlas._hash(after) == delta["scores"], "changed prior scoring")
    return original, after


def observations(folder=ROOT):
    recheck(folder)
    checks = read(folder / "checks.json")
    _check(register() == checks["registration"] and (folder / "columns.yml").read_bytes() == SELECTOR,
           "different contracts or rules")
    packet = branch_probe.load(folder / "replies.json.gz", checks["raw"])
    scores = score(packet)
    _check(atlas._hash(scores) == checks["scores"] and (folder / "layer.json").read_bytes() == layer(scores),
           "changed grading")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--verify", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(args.verify), sort_keys=True))
