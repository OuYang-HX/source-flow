"""Replay the fixed painting lesson ledgers without importing the engine.

Each quality digest covers both the tree and the full query observation.
Each timing digest covers answers only. The ledgers cannot recover payloads
or prove how a run was conducted. Cross-run differences count positions
(quality rows or timing cells), with retained observations shown separately.
"""
import argparse
import json
import re
from itertools import combinations
from pathlib import Path
from statistics import median

if __package__:
    from . import syntax_comparison as panel
else:
    import syntax_comparison as panel

RUNS = ("baseline", "linux-a", "linux-b", "windows")
SHA = re.compile("[0-9a-f]{64}")


def _read(file, mode):
    lines = file.read_text(encoding="utf-8").splitlines()
    panel.check(lines and json.loads(lines[0]) == mode, file.name)
    rows = [json.loads(line) for line in lines[1:]]
    panel.check(all(type(row) is list for row in rows), file.name)
    return lines, rows


def _trace(file):
    _, rows = _read(file, "trace")
    panel.check(len(rows) == len(panel.cells()), file.name)
    for cell, row in zip(panel.cells(), rows):
        panel.check(len(row) == 5 and row[:3] == list(cell)
                    and type(row[1]) is int and type(row[2]) is bool
                    and all(type(n) is int for n in row[3:])
                    and 0 <= row[4] <= row[3], (file.name, cell))
    return rows


def _groups(costs, trace):
    for size in panel.SIZES:
        for wide in (False, True):
            ids = [i for i, cost in enumerate(costs) if cost["cell"][1:] == [size, wide]]
            ratios = [costs[i]["ratio"] for i in ids]
            yield dict(size=size, wide=wide, median=median(ratios),
                       min=min(ratios), max=max(ratios),
                       improved=sum(r > 1 for r in ratios),
                       incomplete=sum(costs[i]["incomplete"] for i in ids),
                       calls=sum(trace[i][3] for i in ids) if trace else None,
                       reused=sum(trace[i][4] for i in ids) if trace else None)


def _run(folder, name):
    baseline = name == "baseline"
    lines, rows = _read(folder / f"{name}.jsonl", "baseline" if baseline else "candidate")
    try:
        report = panel.summarize(lines)
    except (StopIteration, TypeError, IndexError, OverflowError) as exc:
        raise ValueError(f"invalid or truncated ledger {name}") from exc
    observations = dict(quality={}, queries={}, incomplete={})
    count = report["comparisons"]
    quality = observations["quality"]
    for ext, key, source, expected, actual in rows[:count]:
        panel.check(isinstance(actual, str) and SHA.fullmatch(actual), (name, ext, key))
        if key.startswith("retain-"):
            panel.check(source == expected == quality[ext, key[7:]], (name, ext, key))
        quality[ext, key] = actual

    for i, cost in enumerate(report["costs"]):
        cell = cost["cell"]
        cost["cell"] = list(cell)
        start = count + i * panel.ROUNDS
        pairs = rows[start:start + panel.ROUNDS]
        answer = pairs[0][8]
        length = len(panel.lesson(*cell[:2]))
        panel.check(isinstance(answer, str) and SHA.fullmatch(answer), (name, cell))
        for r, row in enumerate(pairs):
            panel.check(type(row[2]) is bool and type(row[1]) is int
                        and all(type(n) is int for n in row[3:8])
                        and row[4] == length and row[7] == cost["incomplete"]
                        and row[8] == answer, (name, cell, r))
        observations["queries"][cell] = answer
        observations["incomplete"][cell] = cost["incomplete"]

    trace = None if baseline else _trace(folder / f"{name}.trace.jsonl")
    report.update(trace=trace, groups=list(_groups(report["costs"], trace)))
    return report, observations


def summarize(folder: Path) -> dict:
    """Group cell medians across grammars. Incomplete counts use one answer per cell."""
    runs, observations = {}, {}
    for name in RUNS:
        runs[name], observations[name] = _run(folder, name)
    differences = []
    for left, right in combinations(RUNS, 2):
        diff = dict(left=left, right=right)
        for field, values in observations[left].items():
            other = observations[right][field]
            positions = [dict(position=list(key), left=value, right=other[key])
                         for key, value in values.items() if value != other[key]]
            diff[field] = dict(count=len(positions), positions=positions)
        differences.append(diff)
    return dict(runs=runs, differences=differences)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(summarize(parser.parse_args().folder), indent=2, allow_nan=False))
