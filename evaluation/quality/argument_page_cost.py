"""Compare grouping costs for the same inert, synthetic Python additions.

Each timing covers the entire PR. Both views share one analysis per round.
Output includes selection and serialization. Decoding, checking and counting
are outside the timers. Sent bytes assume the caller skips empty pages.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from jstring.review import review
from jstring.review_context import context_pages

LIMIT = 4096
QUEUE = "argument-inputs"


def _fixture(count):
    sources, records, expected = {}, [], set()
    for i in range(count):
        path = f"tile_{i:03}.py"
        if i % 2:
            expected.add(path)
            expression = "scale"
        else:
            expression = str(100 + i)
        raw = (f"def draw_{i:03}(scale):\n"
               f"    shade = {expression}\n"
               "    mark(shade)\n").encode()
        sources[path] = raw
        start = raw.rindex(b"shade")
        site = dict(text="shade", range=dict(byteOffset=dict(start=start, end=start + 5)))
        records.append(dict(site, file=path, ruleId="drawing-argument", metaVariables=dict(single={"X": site})))
    return sources, records, expected


def _count(packets, groups, queue):
    rows = {}
    total = sent = pages = empty = 0
    for packet, (sources, _) in zip(packets, groups, strict=True):
        offset = 0
        for raw in packet:
            page = json.loads(raw)
            items = page["items"]
            n = len(sources)
            if queue:
                info = page["queue"]
                n = info["selected"]
                if info["pending"] != len(sources) or info["deferred"] != len(sources) - n:
                    raise ValueError("inconsistent queue totals")
            if (len(raw) > LIMIT or page["offset"] != offset or
                    page["omitted"] != n - offset - len(items)):
                raise ValueError("invalid page boundary")
            pages += 1
            total += len(raw)
            if items:
                sent += len(raw)
            else:
                empty += 1
            for item in items:
                path = item["file"]
                if path in rows or path not in sources or item["status"] != "added":
                    raise ValueError("expected one addition per file")
                rows[path] = item
            offset += len(items)
        if not packet or offset != n:
            raise ValueError("incomplete report")
    digest = sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return rows, dict(items=len(rows), pages=pages, emptyPages=empty, totalBytes=total,
                      sentBytes=sent, recordsSha256=digest)


def measure(count=96, sizes=(1, 8, 96), rounds=3):
    sources, records, expected = _fixture(count)
    reference = {}
    results = []
    for size in sizes:
        groups = []
        for start in range(0, count, size):
            batch = records[start:start + size]
            groups.append(({r["file"]: sources[r["file"]] for r in batch}, batch))
        times = dict(analysis=[], ordinary=[], queue=[])
        views = {}
        for trial in range(rounds):
            begin = perf_counter_ns()
            reports = [review({}, files, hits, before_records=[], captures="X", facts="argument_sources",
                              contract=dict(boundary="function", selection="argument"))
                       for files, hits in groups]
            times["analysis"].append(perf_counter_ns() - begin)
            packets = {}
            modes = [("ordinary", None), ("queue", QUEUE)]
            for name, queue in (reversed(modes) if trial % 2 else modes):
                begin = perf_counter_ns()
                packets[name] = [list(context_pages(report, max_bytes=LIMIT, queue=queue))
                                 for report in reports]
                times[name].append(perf_counter_ns() - begin)
            for name, queue in modes:
                rows, counts = _count(packets[name], groups, queue)
                if reference.setdefault(name, rows) != rows or views.setdefault(name, counts) != counts:
                    raise ValueError("grouping changed records or repeated output changed size")
                if queue and any(reference["ordinary"][p] != row for p, row in rows.items()):
                    raise ValueError("selection changed a retained record")
            del reports, packets
        kept = reference["queue"].keys()
        results.append(dict(filesPerReport=size, reports=len(groups), **views,
                            kept=len(kept), deferred=count - len(kept),
                            falseKeeps=sorted(kept - expected), falseDeferrals=sorted(expected - kept),
                            correct=count - len(expected ^ kept), samplesNs=times,
                            medianNs={k: median(v) for k, v in times.items()}))
    return dict(files=count, expectedKept=len(expected), expectedDeferred=count - len(expected),
                pageBytes=LIMIT, queue=QUEUE, rounds=rounds, groups=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    path = parser.parse_args().output
    result = measure()
    with path.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
