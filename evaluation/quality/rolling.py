"""Three successive drawing edits. See rolling_plan.md for measurement boundaries."""
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import median
import sys
from time import perf_counter_ns

CASES = {"sparse": 4, "wide": 96}
FILES, FUNCTIONS, PAIRS = 256, 36, 6
SEED = 7603
OPTIONS = dict(whole_match=True, facts="syntax", pair_by_context=True)


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _sheet(i, revision):
    ext = ("py", "java", "go", "ts")[i % 4]
    lines = {"java": [f"class Sheet{i} {{"], "go": ["package drawing"]}.get(ext, [])
    for j in range(FUNCTIONS):
        name = f"strokeWidth{i}_{j}"
        width = 700 * 10 ** revision if j == 0 else 100 + j
        lines.append({
            "py": f"def {name}(pen):\n    return pen + {width}",
            "java": f"    int {name}(int pen) {{ return pen + {width}; }}",
            "go": f"func {name}(pen int) int {{ return pen + {width} }}",
            "ts": f"export function {name}(pen: number): number {{ return pen + {width}; }}",
        }[ext])
    if ext == "java":
        lines.append("}")
    return f"Sheet{i}.{ext}", ("\n".join(lines) + "\n").encode()


def _corpus(changes):
    snapshots = [dict(_sheet(i, 0) for i in range(FILES))]
    for step in range(1, 4):
        head = snapshots[-1].copy()
        head.update(_sheet(i, step) for i in range(changes))
        snapshots.append(head)
    selections = []
    for sources in snapshots:
        rows = []
        for path in list(sources)[:4] + list(sources)[-4:]:
            start = sources[path].index(b"pen + ") + len(b"pen + ")
            end = start
            while sources[path][end:end + 1].isdigit():
                end += 1
            rows.append(dict(file=path, text=sources[path][start:end].decode(),
                             range=dict(byteOffset=dict(start=start, end=end))))
        selections.append(rows)
    return snapshots, selections


def _ticket(snapshots, selections):
    return dict(inputs=[_digest([{p: b.decode() for p, b in s.items()}, rows, OPTIONS])
                        for s, rows in zip(snapshots, selections, strict=True)],
                bytes=[sum(map(len, s.values())) for s in snapshots],
                files=FILES, functionsPerFile=FUNCTIONS,
                changed=[sum(a[p] != b[p] for p in a)
                         for a, b in zip(snapshots, snapshots[1:])])


def _schedule():
    rng = Random(SEED)
    schedule = []
    for name in CASES:
        for _ in range(PAIRS):
            schedule.append([name, rng.choice(["cold", "rolling"])])
    rng.shuffle(schedule)
    return schedule


def _answer(report, before, after, rows):
    changed = sorted(p for p in before if before[p] != after[p])
    _check(report["changedFiles"] == changed and not report["sourceErrors"]
           and not report["mappingLimited"] and report["analyses"] == ["syntax"]
           and report["mode"] == "paired", "incomplete review")
    expected = {r["file"]: "changed" if r["file"] in changed else "unchanged" for r in rows}
    _check(len(report["items"]) == len(rows)
           and {r["file"]: r["status"] for r in report["items"]} == expected
           and all(item[side]["facts"]["syntax"]["complete"] for item in report["items"]
                   for side in ("before", "after")), "unexpected drawing verdict")
    return _digest(report)


def _arm(snapshots, selections, rolling):
    from jstring.review import PreparedBase, review

    prepared = None
    result = dict(prepare=0, review=[], update=[], reports=[])
    if rolling:
        start = perf_counter_ns()
        prepared = PreparedBase(snapshots[0], records_only=True)
        result["prepare"] = perf_counter_ns() - start
    for i, head in enumerate(snapshots[1:]):
        before, rows = snapshots[i], selections[i + 1]
        start = perf_counter_ns()
        report = review(before, head, rows, before_records=selections[i],
                        prepared_base=prepared, **OPTIONS)
        result["review"].append(perf_counter_ns() - start)
        if rolling:
            start = perf_counter_ns()
            prepared = prepared.updated(head)
            result["update"].append(perf_counter_ns() - start)
        result["reports"].append(_answer(report, before, head, rows))
    return result


def session(output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=False)
    cases = {name: _corpus(n) for name, n in CASES.items()}
    tickets = {name: _ticket(*case) for name, case in cases.items()}
    pairs = []
    for name, first in _schedule():
        pair = dict(case=name, first=first)
        for arm in (first, "rolling" if first == "cold" else "cold"):
            pair[arm] = _arm(*cases[name], arm == "rolling")
        _check(pair["cold"]["reports"] == pair["rolling"]["reports"], "different reports")
        pairs.append(pair)
    raw = dict(seed=SEED, system=sys.platform, python=list(sys.version_info[:3]),
               tickets=tickets, pairs=pairs)
    (output / "pairs.json").write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return summary(output)


def _total(arm, rolling):
    times = arm["review"] + arm["update"]
    if rolling:
        times.append(arm["prepare"])
    _check(len(arm["review"]) == 3 and len(arm["update"]) == (3 if rolling else 0)
           and all(type(t) is int and t > 0 for t in times)
           and (rolling or arm["prepare"] == 0), "invalid timing")
    return sum(times)


def summary(output: Path) -> dict:
    """Rebuild the input tickets and audit the saved pairs without calling review."""
    raw = json.loads((output / "pairs.json").read_text(encoding="utf-8"))
    tickets = {name: _ticket(*_corpus(n)) for name, n in CASES.items()}
    _check(raw["seed"] == SEED and raw["tickets"] == tickets, "changed inputs")
    _check([[p["case"], p["first"]] for p in raw["pairs"]] == _schedule(), "pair order")
    results = {}
    for name in CASES:
        pairs = [p for p in raw["pairs"] if p["case"] == name]
        reports = pairs[0]["cold"]["reports"]
        _check(len(reports) == len(set(reports)) == 3
               and all(len(h) == 64 and len(bytes.fromhex(h)) == 32 for h in reports)
               and all(p[k]["reports"] == reports for p in pairs for k in ("cold", "rolling")),
               "report mismatch")
        cold = [_total(p["cold"], False) for p in pairs]
        rolling = [_total(p["rolling"], True) for p in pairs]

        def steps(arm, field):
            return [median(p[arm][field][i] for p in pairs) for i in range(3)]

        results[name] = dict(ticket=tickets[name], reports=reports, pairs=len(pairs),
                             medianRollingOverCold=median(r / c for r, c in zip(rolling, cold)),
                             medianNs=dict(cold=median(cold), rolling=median(rolling),
                                           prepare=median(p["rolling"]["prepare"] for p in pairs),
                                           coldReview=steps("cold", "review"),
                                           rollingReview=steps("rolling", "review"),
                                           update=steps("rolling", "update")))
    return dict(system=raw["system"], python=raw["python"], rawDigest=_digest(raw), cases=results)
