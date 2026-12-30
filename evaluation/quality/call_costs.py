"""Post-reveal wall times. One process, fresh Inspector per file and arm.

Run with the frozen panel's locator environment and a new output directory:
python -B -m evaluation.quality.call_costs collect DIRECTORY
python -B -m evaluation.quality.call_costs summarize DIRECTORY

Locator time includes 208 sequential ast-grep launches and temporary files.
It is a separate measurement, not a lower bound for a batched locator.
"""
from hashlib import sha256
import json
from pathlib import Path
import platform
from statistics import median
from time import perf_counter_ns

from .call_panel.evaluation.quality import call_budget_panel as p

GROUPS = {"all": 208, "java": 24, "python": 24}
ARMS = ("call_totals", "invocations")
WARMUP = 2
PAIRS = 16


def digest(data):
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def panel():
    if platform.system() == "Windows":
        from .totals_study import registration
        with registration():
            rows = list(p.frozen())
    else:
        rows = list(p.frozen())
    for row, sel in rows:
        if row["file"] != sel["file"] or not sel["exact"]:
            raise ValueError("selection mismatch")
    groups = {name: [(r, s["hits"][0]) for r, s in rows
                     if name == "all" or r["language"] == name] for name in GROUPS}
    if {k: len(v) for k, v in groups.items()} != GROUPS:
        raise ValueError("panel size mismatch")
    return groups


def independent(facts, maximum):
    if not all(f["complete"] for f in facts):
        return dict(complete=False, comparison="unknown")
    low = sum(int(f["minCount"]) for f in facts)
    high = sum(int(f["maxCount"]) for f in facts)
    return dict(complete=True, minCount=str(low), maxCount=str(high),
                comparison=p.compare(low, high, maximum))


def measure(Inspector, rows, arm):
    setup = query = 0
    answers = []
    for row, hit in rows:
        file = row["file"]
        sources = {file: row["source"]}
        sites = hit["sites"]
        ranges = [(s["start"], s["end"]) for s in sites]
        contract = dict(sites=sites, maximum=row["maximum"])
        start = perf_counter_ns()
        inspector = Inspector(sources)
        ready = perf_counter_ns()
        if arm == "call_totals":
            answer = inspector.assess(file, hit["start"], hit["end"],
                                      fact=arm, contract=contract)["facts"][arm]
        else:
            results = inspector.at_many(file, ranges, facts=arm)
            facts = [x["facts"][arm] for x in results]
            answer = dict(sites=facts, total=independent(facts, row["maximum"]))
        end = perf_counter_ns()
        setup += ready - start
        query += end - ready
        answers.append(answer)
        del inspector
    return dict(arm=arm, setupNs=setup, queryNs=query, digest=digest(answers)), answers


def schedule():
    for name in GROUPS:
        for i in range(-WARMUP, PAIRS):
            for arm in ARMS[::-1] if i % 2 else ARMS:
                yield name, i, arm


def collect(folder):
    import jstring

    groups = panel()
    folder.mkdir(parents=True)
    start = perf_counter_ns()
    located = [p.locate(row) for row, _ in groups["all"]]
    elapsed = perf_counter_ns() - start
    if located != p.read(p.OUT / "selection.jsonl"):
        raise ValueError("locator changed")
    answers = {}
    with (folder / "samples.jsonl").open("x") as stream:
        for name, i, arm in schedule():
            sample, result = measure(jstring.Inspector, groups[name], arm)
            answers.setdefault(arm, result)
            stream.write(p.lines([dict(group=name, pair=i, **sample)]))
    meta = dict(python=platform.python_version(), system=platform.system(),
                version=jstring.__version__, locatorNs=elapsed,
                selection=digest(located), panel=digest(groups["all"]), answers=answers)
    (folder / "run.json").write_text(json.dumps(meta, sort_keys=True) + "\n")


def coverage(rows, answers, arm):
    complete = exact = comparisons = 0
    for (row, hit), answer in zip(rows, answers, strict=True):
        if arm == "invocations":
            sites = answer["sites"]
            if ([f["byteOffset"] for f in sites] != hit["sites"]
                    or independent(sites, row["maximum"]) != answer["total"]):
                raise ValueError("site mismatch")
            answer = answer["total"]
        elif (answer["complete"] or not row["truth"]["complete"]) and p.judge(row, answer) != "pass":
            raise ValueError("unexpected call_totals result")
        if answer["complete"]:
            complete += 1
            truth = row["truth"]
            comparisons += answer["comparison"] == truth["comparison"]
            exact += all(answer.get(k) == v for k, v in truth.items())
    return dict(complete=complete, exact=exact, correctComparison=comparisons,
                unanswered=len(rows) - complete)


def positive(value):
    if type(value) is not int or value <= 0:
        raise ValueError("invalid time")
    return value


def summarize(folder: Path) -> dict:
    groups = panel()
    run = json.loads((folder / "run.json").read_text())
    if (run["panel"] != digest(groups["all"])
            or run["selection"] != digest(p.read(p.OUT / "selection.jsonl"))):
        raise ValueError("wrong panel")
    indices = {row["file"]: i for i, (row, _) in enumerate(groups["all"])}
    report = {}
    samples = {}
    for name, rows in groups.items():
        report[name] = dict(functions=len(rows), bounded=sum(
            row["truth"]["complete"] for row, _ in rows))
        for arm in ARMS:
            answers = run["answers"][arm]
            if len(answers) != GROUPS["all"]:
                raise ValueError("answer count")
            subset = [answers[indices[row["file"]]] for row, _ in rows]
            report[name][arm] = dict(digest=digest(subset), **coverage(rows, subset, arm))
            samples[name, arm] = []
    for (name, i, arm), item in zip(schedule(), p.read(folder / "samples.jsonl"), strict=True):
        if ((item["group"], item["pair"], item["arm"]) != (name, i, arm)
                or item["digest"] != report[name][arm]["digest"]):
            raise ValueError("changed order or answers")
        times = [positive(item[k]) for k in ("setupNs", "queryNs")]
        if i >= 0:
            samples[name, arm].append(times)
    for (name, arm), times in samples.items():
        setup, query = zip(*times)
        report[name][arm].update(medianSetupNs=median(setup), medianQueryNs=median(query),
                                 medianCombinedNs=median(map(sum, times)))
    return dict(groups=report, locatorNs=positive(run["locatorNs"]),
                locatorProcesses=GROUPS["all"], pairs=PAIRS, warmupPairs=WARMUP,
                environment={k: run[k] for k in ("python", "system", "version")})


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["collect", "summarize"])
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.action == "collect":
        collect(args.folder)
    print(json.dumps(summarize(args.folder), indent=2))
