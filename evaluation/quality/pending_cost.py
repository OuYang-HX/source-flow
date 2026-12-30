"""Paired classroom review and pagination. Checksums detect damage, not forgery."""
from __future__ import annotations

import gc
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter_ns
import tracemalloc

from .branch_cost import _check, _compact, _digest, engine_digest
from .visit_cost import _sha

_ROOT = Path(__file__).resolve().parents[2]
_PAIRS = {"ns": 12, "peakBytes": 4}
_CHILD = """
import sys, os
sys.path.insert(0, os.getcwd())
from evaluation.quality.pending_cost import _child
_child()
"""


def _jobs():
    from .isolation_cost import jobs
    keys = ("distinct/512", "repeated/512")
    base = [j for j in jobs()[0] if j["id"] in keys]
    _check(tuple(j["id"] for j in base) == keys, "changed jobs")
    work = []
    source = "".join(f"def mix{i}():\n    total = 5 + 2\n    return total\n" for i in range(512))
    spans = []
    pos = 0
    for _ in range(512):
        pos = source.index("return total", pos) + len("return ")
        spans.append([pos, pos + 5])
    for job, offsets in zip(base, (spans, spans[:128] * 4), strict=True):
        _check(job["mode"] == "reports" and job["file"] == "paper.py" and
               job["source"] == source and job["spans"] == offsets, "changed classroom input")
        for n in (0, 1, 512):
            work.append(dict(job, id=f"{job['id']}/{n}",
                             after=source.replace("total = 5 + 2", "total = 5 - 2", n)))
    return work


def _schedule(work):
    for metric, count in _PAIRS.items():
        for pair in range(count):
            start = pair % len(work)
            for job in work[start:] + work[:start]:
                for pending in ((True, False) if pair % 2 else (False, True)):
                    yield job, dict(pair=pair, metric=metric, pending=pending,
                                    id=job["id"], work=_digest(job))


def _verify():
    from evaluation.cwe import replay
    _check(Path.cwd().resolve() == _ROOT and Path(replay.__file__).resolve() ==
           _ROOT / "evaluation/cwe/replay.py", "wrong checkout")
    for name, module in list(sys.modules.items()):
        if module is not None and (name == "jstring" or name.startswith("jstring.")):
            file = Path(module.__file__).resolve()
            _check(file.is_relative_to(_ROOT / "jstring") and file.suffix == ".py", "wrong engine")
    return _sha(engine_digest())


def _answer(report, pages, pending, size):
    _check(report.get("pendingOnly") is True if pending else "pendingOnly" not in report,
           "wrong flag")
    result = report.copy()
    result.pop("pendingOnly", None)
    items = result["items"]
    _check(type(items) is list and all(type(x["needsReview"]) is bool for x in items), "bad items")
    rows = [x for x in items if x["needsReview"]]
    _check(len(items) == (len(rows) if pending else size) and
           type(result["summary"]["total"]) is int and result["summary"]["total"] == size and
           type(result["summary"]["needsReview"]) is int and
           result["summary"]["needsReview"] == len(rows), "lost records")
    result["items"] = rows
    seen = 0
    hashes = []
    for page in pages:
        _check(type(page) is bytes and 0 < len(page) <= 65536, "bad page")
        data = json.loads(page)
        _check(data["offset"] == seen and type(data["items"]) is list, "bad pagination")
        seen += len(data["items"])
        _check(data["omitted"] == len(rows) - seen, "wrong remainder")
        hashes.append(sha256(page).hexdigest())
    _check(hashes and seen == len(rows), "missing pages")
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return dict(total=size, needsReview=len(rows), filtered=sha256(encoded.encode()).hexdigest(),
                pages=hashes)


def _child():
    from jstring.review import review
    from jstring.review_context import context_pages
    engine = _verify()
    job, meta = json.load(sys.stdin)
    _check(_digest(job) == meta["work"] and job["id"] == meta["id"], "wrong job")
    file = job["file"]
    before, after = ({file: job[k].encode()} for k in ("source", "after"))
    records = []
    for i, (a, b) in enumerate(job["spans"]):
        point = dict(text=before[file][a:b].decode(), range=dict(byteOffset=dict(start=a, end=b)))
        records.append(dict(point, file=file, ruleId=str(i), metaVariables=dict(single=dict(X=point))))
    pending = meta["pending"]

    def run():
        report = review(before, after, records, before_records=records, captures="X",
                        facts="symbols,value", pending_only=pending)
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
    answer = _answer(report, pages, pending, len(records))
    _check(engine == _verify(), "engine changed")
    sys.stdout.buffer.write(_compact(dict(meta, engine=engine, sample=sample, answer=answer,
                                          report=_digest(report))))


def _stats(pairs):
    full, pending = pairs
    def describe(values):
        return dict(median=median(values), p95=sorted(values)[(95 * len(values) - 1) // 100])
    ratios = [b / a for a, b in zip(full, pending, strict=True)]
    return dict(full=describe(full), pending=describe(pending), ratio=median(ratios),
                pairedRatios=ratios)


def _validate(work, trials, engine):
    _sha(engine)
    _check(type(trials) is list and len(trials) == 2 * sum(_PAIRS.values()) * len(work),
           "bad inventory")
    answers, reports = {}, {}
    samples = {job["id"]: {m: ([], []) for m in _PAIRS} for job in work}
    for row, (job, meta) in zip(trials, _schedule(work), strict=True):
        _check(type(row) is dict, "bad trial")
        rest = row.copy()
        value = rest.pop("sample", None)
        answer = rest.pop("answer", None)
        digest = _sha(rest.pop("report", None))
        _check(_compact(rest) == _compact(dict(meta, engine=engine)), "wrong schedule or engine")
        _check(type(value) is int and 0 < value < 2**63, "bad sample")
        key, pending = job["id"], meta["pending"]
        _check(type(answer) is dict and set(answer) == {"total", "needsReview", "filtered", "pages"}
               and type(answer["total"]) is int and answer["total"] == len(job["spans"])
               and type(answer["needsReview"]) is int and 0 <= answer["needsReview"] <= answer["total"]
               and type(answer["pages"]) is list and
               1 <= len(answer["pages"]) <= max(1, answer["needsReview"]), "bad answer")
        _sha(answer["filtered"])
        for page in answer["pages"]:
            _sha(page)
        _check(answers.setdefault(key, answer) == answer and
               reports.setdefault((key, pending), digest) == digest, "changed result")
        samples[key][meta["metric"]][int(pending)].append(value)
    for prefix in ("distinct/512/", "repeated/512/"):
        counts = [a["needsReview"] for k, a in answers.items() if k.startswith(prefix)]
        _check(0 in counts and 512 in counts and any(0 < n < 512 for n in counts), "missing coverage")
    return {k: dict(answers[k], **{m: _stats(v) for m, v in metrics.items()})
            for k, metrics in samples.items()}


def measure(path):
    work = _jobs()
    engine = _sha(engine_digest())
    trials = []
    for job, meta in _schedule(work):
        raw = subprocess.check_output([sys.executable, "-I", "-B", "-X", "utf8", "-c", _CHILD],
                                      cwd=_ROOT, input=_compact([job, meta]), timeout=180)
        row = json.loads(raw)
        _check(_compact(row) == raw, "invalid child output")
        trials.append(row)
    _validate(work, trials, engine)
    data = dict(work=_digest(work), engine=engine, trials=trials)
    data["checksum"] = _digest(data)
    with Path(path).open("xb") as stream:
        stream.write(_compact(data))


def summarize(path, engine_digest):
    work = _jobs()
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    _check(type(data) is dict and _compact(data) == raw and
           data.pop("checksum", None) == _digest(data), "corrupt run")
    trials = data.pop("trials", None)
    _check(data == dict(work=_digest(work), engine=_sha(engine_digest)), "changed inputs")
    groups = _validate(work, trials, engine_digest)
    return dict(data, pairs=dict(_PAIRS), rawSha256=sha256(raw).hexdigest(), groups=groups)
