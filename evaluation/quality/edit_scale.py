"""Paired cold snapshot benchmark. See edit_scale.md."""
import argparse
import hashlib
import itertools
import json
import os
import time
from pathlib import Path
from statistics import median

CELLS = list(itertools.product((6, 18), (1, 10, 40), ("local", "wide")))
ARMS = ("default", "incremental")


def fixture(kib, changed, width):
    before, after, records = {}, {}, []
    for i in range(40):
        name = f"Sketch{i:02}"
        path = name + ".java"
        header = f'class {name} {{\n  String caption() {{ return "art"; }}\n'
        line = '  String shade%03d() { return "red"; }\n'
        count = (1024 * kib - len(header) - 2) // len(line % 0)
        lines = [line % j for j in range(count)]
        before[path] = (header + "".join(lines) + "}\n").encode()
        if i < changed:
            for j in range(count) if width == "wide" else [count // 2]:
                lines[j] = lines[j].replace('"red"', '"tan"')
        after[path] = (header + "".join(lines) + "}\n").encode()
        start = header.index('"art"')
        span = dict(text='"art"', range=dict(byteOffset=dict(start=start, end=start + 5)))
        records.append(dict(span, file=path, metaVariables=dict(single=dict(TITLE=span))))
    return before, after, records


def measure(data, incremental):
    from jstring.review import review

    before, after, records = data
    stats = {}
    options = {"incremental_syntax": True} if incremental else {}
    cpu = time.process_time_ns()
    start = time.perf_counter_ns()
    report = review(before, after, records, captures="TITLE", before_records=records,
                    include_values=True, stats=stats, **options)
    wall = time.perf_counter_ns() - start
    cpu = time.process_time_ns() - cpu
    digest = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()
    return report, dict(wall=wall, cpu=cpu, digest=digest,
                        incrementalFiles=stats.pop("incrementalFiles", 0), stats=stats)


def pair(cell, number, stream):
    data = fixture(*cell)
    first = (number + CELLS.index(cell)) % 2
    row = dict(cell=cell, round=number, first=ARMS[first],
               snapshotBytes=sum(map(len, data[0].values())))
    reports = []
    try:
        for arm in (first, 1 - first):
            report, row[ARMS[arm]] = measure(data, bool(arm))
            reports.append(report)
        if reports[0] != reports[1] or row["default"]["stats"] != row["incremental"]["stats"]:
            raise ValueError("different reports or counters")
        if (report["sourceErrors"] or report["changedFiles"] != list(data[0])[:cell[1]]
                or report["summary"]["byStatus"] != {"unchanged": 40}
                or any(item[side]["values"] != ["art"] for item in report["items"]
                       for side in ("before", "after"))):
            raise ValueError("unexpected review")
    except Exception as error:
        row["failure"] = type(error).__name__
        raise
    finally:
        print(json.dumps(row), file=stream, flush=True)
    return sum(row[a]["cpu"] for a in ARMS)


def run(stream):
    if os.getenv("PYTHONHASHSEED") != "0":
        raise ValueError("set PYTHONHASHSEED=0")
    pilot = sum(pair(c, -1, stream) for c in CELLS)
    limit = max(2, min(24, 2 * int(80e9 / pilot)))
    used = 0
    for number in range(limit):
        offset = number % len(CELLS)
        for cell in CELLS[offset:] + CELLS[:offset]:
            used += pair(cell, number, stream)
        if number % 2 and used >= 190e9:
            break
    print(json.dumps(dict(rounds=number + 1, cpu=used, pilot=pilot)), file=stream)


def summarize(lines):
    rows = [json.loads(line) for line in lines]
    if not rows or "rounds" not in rows[-1]:
        raise ValueError("incomplete run")
    footer = rows.pop()
    rounds = footer["rounds"]
    if rounds not in range(2, 25, 2) or len(rows) != len(CELLS) * (rounds + 1):
        raise ValueError("wrong pair count")
    groups = {cell: [] for cell in CELLS}
    used = pilot = 0
    for index, row in enumerate(rows):
        block, position = divmod(index, len(CELLS))
        number = block - 1
        cell = CELLS[(position + max(0, number)) % len(CELLS)]
        if ("failure" in row or tuple(row["cell"]) != cell or row["round"] != number
                or row["first"] != ARMS[(number + CELLS.index(cell)) % 2]):
            raise ValueError("invalid pair sequence")
        a, b = (row[arm] for arm in ARMS)
        if (a["digest"] != b["digest"] or a["stats"] != b["stats"]
                or a["incrementalFiles"] or not 0 <= b["incrementalFiles"] <= cell[1]
                or min(a["wall"], b["wall"], a["cpu"], b["cpu"]) <= 0):
            raise ValueError("invalid observation")
        if number < 0:
            pilot += a["cpu"] + b["cpu"]
        else:
            used += a["cpu"] + b["cpu"]
            groups[cell].append(row)
    if used != footer["cpu"] or pilot != footer["pilot"]:
        raise ValueError("inconsistent CPU totals")
    result = []
    for (size, changed, width), sample in groups.items():
        ratios = [r["default"]["wall"] / r["incremental"]["wall"] for r in sample]
        times = {arm + clock.title() + "Ms": round(median(
            r[arm][clock] for r in sample) / 1e6, 3)
            for arm in ARMS for clock in ("wall", "cpu")}
        result.append(dict(kib=size, changed=changed, width=width, pairs=rounds,
                           snapshotBytes=sample[0]["snapshotBytes"],
                           incrementalFiles=sorted({r["incremental"]["incrementalFiles"]
                                                    for r in sample}),
                           ratio=round(median(ratios), 4),
                           wins=sum(x > 1 for x in ratios), **times))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "summarize"))
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.action == "run":
        with args.path.open("x", encoding="utf-8") as stream:
            run(stream)
    else:
        with args.path.open(encoding="utf-8") as stream:
            print(json.dumps(summarize(stream), indent=2))


if __name__ == "__main__":
    main()
