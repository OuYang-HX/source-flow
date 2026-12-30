"""Offline checkout comparison. Checksums detect accidental damage, not forgery."""
from __future__ import annotations

from collections import Counter
import gc
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
import tracemalloc

from evaluation.quality.pending_cost import _check, _compact, _digest, _sha, _stats, _verify

_PAIRS = {"ns": 12, "peakBytes": 4}
_CHILD = """
import os, runpy, sys
sys.path.insert(0, os.getcwd())
runpy.run_path(sys.argv[1])['_child']()
"""


def _jobs():
    for mode in ("paired", "ambiguous", "units"):
        lines, spans, offset = [], [], 0
        for i in range(512):
            name = 0 if mode == "ambiguous" and i == 100 else i
            line = f"def mix{name}():\n    return 5 + 2\n"
            end = offset + len(line) - 1
            spans.append([offset if mode == "units" else end - 5, end])
            lines.append(line)
            offset += len(line)
        if mode == "ambiguous":
            spans[3] = spans[2]  # identical location and rule on both sides
        source = "".join(lines)
        for edits in (0, 1, 512):
            yield dict(id=f"{mode}/512/{edits}", mode=mode, edits=edits, spans=spans,
                       source=source, after=source.replace("+", "-", edits))


def _schedule(work):
    for metric, count in _PAIRS.items():
        for pair in range(count):
            start = pair % len(work)
            for job in work[start:] + work[:start]:
                for side in (("after", "before") if pair % 2 else ("before", "after")):
                    yield job, dict(pair=pair, metric=metric, side=side,
                                    id=job["id"], work=_digest(job))


def _expected(job):
    # Include each side separately for unpaired records. A mapped namesake
    # must still prevent scope fallback for the edited first function.
    rows = Counter()
    for i, (a, b) in enumerate(job["spans"]):
        edited = i < job["edits"]
        if job["mode"] == "ambiguous" and (i in (2, 3) or (edited and i in (0, 100))):
            for side in ("before", "after"):
                rows["unpaired", side, a, b] += 1
        else:
            rows["scope" if edited else "mapped", "both", a, b] += 1
    return rows


def _counts(expected):
    return dict(Counter(method for method, *_ in expected.elements()))


def _answer(job, report, pages):
    mode = "units" if job["mode"] == "units" else "paired"
    _check(report["mode"] == mode and not report["sourceErrors"] and not report["mappingLimited"]
           and "pendingOnly" not in report, "invalid review")
    rows = Counter()
    for item in report["items"]:
        sides = [k for k in ("before", "after") if k in item]
        method = {"changed": "scope", "unchanged": "mapped", "unpaired": "unpaired"}[item["status"]]
        _check(len(sides) == (1 if method == "unpaired" else 2)
               and ("position-not-mapped" in item["reasons"]) == (method == "scope")
               and item["needsReview"] is (method != "mapped"), "wrong pairing")
        span = item[sides[0]]["byteOffset"]
        _check(all(item[k]["byteOffset"] == span for k in sides), "crossed locations")
        rows[method, sides[0] if len(sides) == 1 else "both", span["start"], span["end"]] += 1
    _check(rows == _expected(job), "wrong locations or method")
    pending = [item for item in report["items"] if item["needsReview"]]
    summary = dict(total=len(report["items"]), needsReview=len(pending),
                   byStatus=dict(Counter(item["status"] for item in report["items"])))
    _check(_compact(report["summary"]) == _compact(summary), "wrong totals")
    hashes, seen = [], 0
    for page in pages:
        _check(type(page) is bytes and 0 < len(page) <= 65536, "invalid page")
        data = json.loads(page)
        _check(data["offset"] == seen and type(data["items"]) is list, "wrong offset")
        for item in data["items"]:
            _check(seen < len(pending) and all(item[k] == pending[seen][k]
                   for k in ("file", "ruleId", "capture", "status", "reasons")), "wrong context")
            seen += 1
        _check(data["omitted"] == report["summary"]["needsReview"] - seen, "wrong remainder")
        hashes.append(sha256(page).hexdigest())
    _check(seen == report["summary"]["needsReview"], "missing pages")
    return dict(methods=_counts(rows), report=_digest(report), pages=hashes)


def _child():
    from jstring.review import review
    from jstring.review_context import context_pages
    engine = _verify()
    job, meta = json.load(sys.stdin)
    _check(_digest(job) == meta["work"] and job["id"] == meta["id"], "wrong job")
    file = "paper.py"
    before, after = ({file: job[k].encode()} for k in ("source", "after"))

    def records(code):
        result = []
        for a, b in job["spans"]:
            p = dict(text=code[a:b].decode(), range=dict(byteOffset=dict(start=a, end=b)))
            result.append(dict(p, file=file, ruleId="math", metaVariables=dict(single=dict(X=p))))
        return result

    options = {} if job["mode"] == "units" else dict(
        after_records=records(after[file]), before_records=records(before[file]),
        captures="X", facts="symbols,value")

    def run():
        report = review(before, after, **options)
        return report, list(context_pages(report, max_bytes=65536))

    _check(not tracemalloc.is_tracing(), "unexpected tracing")
    gc.collect()
    if meta["metric"] == "ns":
        start = perf_counter_ns()
        report, pages = run()
        sample = perf_counter_ns() - start
    else:
        tracemalloc.start()
        report, pages = run()
        sample = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
    answer = _answer(job, report, pages)
    _check(_verify() == engine, "engine changed")
    sys.stdout.buffer.write(_compact(dict(meta, engine=engine, sample=sample, answer=answer)))


def _trial(root, job, meta):
    raw = subprocess.check_output([sys.executable, "-I", "-B", "-X", "utf8", "-c", _CHILD,
                                   str(Path(__file__).resolve())], cwd=root,
                                  input=_compact([job, meta]), timeout=180)
    row = json.loads(raw)
    _check(_compact(row) == raw, "invalid child output")
    return row


def _stats_by_side(values):
    stats = _stats(values)
    stats["before"] = stats.pop("full")
    stats["after"] = stats.pop("pending")
    return stats


def _validate(work, trials, engines):
    _check(type(trials) is list and len(trials) == 2 * sum(_PAIRS.values()) * len(work),
           "bad inventory")
    expected = {job["id"]: _counts(_expected(job)) for job in work}
    samples = {k: {metric: ([], []) for metric in _PAIRS} for k in expected}
    answers = {}
    for row, (job, meta) in zip(trials, _schedule(work), strict=True):
        _check(type(row) is dict, "bad trial")
        rest = row.copy()
        value = rest.pop("sample", None)
        answer = rest.pop("answer", None)
        side, key = meta["side"], job["id"]
        _check(_compact(rest) == _compact(dict(meta, engine=engines[side])), "wrong schedule or engine")
        _check(type(value) is int and 0 < value < 2**63, "bad sample")
        methods = expected[key]
        pending = methods.get("scope", 0) + methods.get("unpaired", 0)
        _check(type(answer) is dict and set(answer) == {"methods", "report", "pages"}
               and _compact(answer["methods"]) == _compact(methods)
               and type(answer["pages"]) is list and 1 <= len(answer["pages"]) <= max(1, pending),
               "invalid answer")
        _sha(answer["report"])
        for page in answer["pages"]:
            _sha(page)
        _check(answers.setdefault(key, answer) == answer, "changed result")
        samples[key][meta["metric"]][int(side == "after")].append(value)
    return {k: dict(answers[k], **{m: _stats_by_side(v) for m, v in metrics.items()})
            for k, metrics in samples.items()}


def measure(path, before, after):
    """Launch both roots with this interpreter. Write a new file only on success."""
    work = list(_jobs())
    roots = dict(before=Path(before).resolve(strict=True), after=Path(after).resolve(strict=True))
    trials, engines = [], {}
    for job, meta in _schedule(work):
        side = meta["side"]
        row = _trial(roots[side], job, meta)
        _check(engines.setdefault(side, _sha(row["engine"])) == row["engine"], "engine changed")
        trials.append(row)
    _validate(work, trials, engines)
    data = dict(work=_digest(work), engines=engines, trials=trials)
    data["checksum"] = _digest(data)
    with Path(path).open("xb") as stream:
        stream.write(_compact(data))


def summarize(path, before_sha, after_sha):
    """Validate against independently obtained engine digests. Ratios are after / before."""
    work = list(_jobs())
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    _check(type(data) is dict and _compact(data) == raw and
           data.pop("checksum", None) == _digest(data), "corrupt run")
    trials = data.pop("trials", None)
    engines = dict(before=_sha(before_sha), after=_sha(after_sha))
    _check(data == dict(work=_digest(work), engines=engines), "changed inputs")
    groups = _validate(work, trials, engines)
    return dict(data, pairs=dict(_PAIRS), rawSha256=sha256(raw).hexdigest(), groups=groups)
