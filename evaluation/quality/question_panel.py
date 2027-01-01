"""Collect exact argument captures, decisions and actual review pages in a single pass."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from evaluation.cwe import experiment, grammars
from jstring.review import review
from jstring.review_context import context_json
from . import atlas, call_observations as calls, finite_positions, measure_study
from .replay import _check
from .scaling import digest


def selector(rows):
    languages = sorted(set(calls.label(c) for c in rows.values()))
    return "---\n".join(
        f"id: {key}\nlanguage: {finite_positions._label(key.split('-')[-1])}\nseverity: info\n"
        f"message: Observe one positional input\nrule:\n  all:\n    - kind: {calls.RULES[key]}\n"
        "    - pattern: $F($X)\n" for key in languages).encode()


def register(script, fixtures, rows, models):
    paths = [Path(m.__file__) for m in (fixtures, calls, finite_positions, measure_study, experiment, grammars)]
    return dict(scripts={p.name: digest(p) for p in (Path(script), Path(__file__), *paths)},
                cases=atlas._hash(rows), selector=sha256(selector(rows)).hexdigest(), models=models)


def locate(rows):
    exe = shutil.which(os.environ.get("AST_GREP", "ast-grep"))
    _check(exe and subprocess.check_output([exe, "--version"], text=True, timeout=15).strip()
           == "ast-grep 0.51.4", "expected ast-grep 0.51.4")
    files = calls.population(rows)
    with TemporaryDirectory() as folder:
        temp = Path(folder)
        root = temp / "classroom"
        root.mkdir()
        for name, (_, text, _) in files.items():
            _check(Path(name).name == name and ".." not in name, "unexpected input name")
            (root / name).write_bytes(text.encode())
        pack = temp / "calls.yml"
        pack.write_bytes(selector(rows))
        args = grammars.arguments("arkts" if any(n.endswith(".ets") for n in files) else "ordinary", temp)
        cmd = [str(Path(exe).resolve()), "scan", *args, "--rule", str(pack.resolve()),
               "--json=stream", "--threads", "1", "--no-ignore", "global", "--no-ignore", "parent", "."]
        result = subprocess.run(cmd, cwd=root, capture_output=True, timeout=90)
        _check(not result.returncode, result.stderr.decode(errors="replace")[:512] or "selector failure")
    hits = {k: [] for k in rows}
    for line in result.stdout.splitlines():
        item = json.loads(line)
        name = item["file"].replace("\\", "/").removeprefix("./")
        key, text, _ = files[name]
        _check(item["ruleId"] == calls.label(rows[key]) and item["severity"] == "info"
               and item["language"] == finite_positions._label(name.rsplit(".", 1)[1]), "wrong rule")
        raw = text.encode()
        hit = experiment._span(item, raw)
        arg = experiment._span(item["metaVariables"]["single"]["X"], raw)
        hits[key].append([*hit, *arg])
    return {k: sorted(v) for k, v in hits.items()}


def position(c):
    return [c[k] for k in ("start", "end", "argStart", "argEnd")]


def account(rows, hits):
    _check(hits.keys() == rows.keys(), "changed locator inputs")
    totals, cells, keys = Counter(), {}, set()
    for k, c in rows.items():
        seen = hits[k]
        _check(len(seen) == len(set(map(tuple, seen))), "duplicate observations")
        _check(all(0 <= a <= lo < hi <= b <= len(c["source"].encode()) and (a < lo or hi < b)
                   for a, b, lo, hi in seen), "invalid argument capture")
        found = position(c) in seen
        if found:
            keys.add(k)
        counts = dict(inputs=1, reached=int(found), candidates=len(seen), unlabelled=len(seen)-int(found))
        totals.update(counts)
        cells.setdefault(c["language"], Counter()).update(counts)
    return dict(astGrep="ast-grep 0.51.4", totals=totals, perLanguage=cells), keys


def _review(c, hit):
    raw, path = c["source"].encode(), c["file"]

    def node(a, b):
        return dict(text=raw[a:b].decode(), range=dict(byteOffset=dict(start=a, end=b)))
    a, b, lo, hi = hit
    row = dict(node(a, b), file=path, ruleId=calls.label(c), metaVariables=dict(single={"X": node(lo, hi)}))
    return review(None, {path: raw}, [row], facts=c["fact"], captures="X", contract=c["options"])


def collect(rows, question):
    start = perf_counter_ns()
    hits = locate(rows)
    times = Counter(locate=perf_counter_ns()-start)
    _, reached = account(rows, hits)
    answers = {}
    for k, c in rows.items():
        if k not in reached:
            continue
        hit = next(h for h in hits[k] if h == position(c))
        start = perf_counter_ns()
        report = _review(c, hit)
        first = perf_counter_ns()
        plain = context_json(report)
        second = perf_counter_ns()
        filtered = context_json(report, queue=question)
        last = perf_counter_ns()
        times.update(review=first-start, plain=second-first, queue=last-second)
        answers[k] = dict(report=report, plain=len(plain), size=len(filtered), queue=json.loads(filtered)["queue"])
    return dict(hits=hits, answers=answers), dict(times)


def check_page(saved, c, question):
    report = saved["report"]
    item, = report["items"]
    side = item["after"]
    _check(item["file"] == c["file"] and side["language"] == c["language"]
           and side["byteOffset"] == dict(start=c["argStart"], end=c["argEnd"]), "changed argument")
    a, b = context_json(report), context_json(report, queue=question)
    plain, filtered = json.loads(a), json.loads(b)
    sent = bool(filtered["items"])
    _check(saved["queue"] == filtered["queue"] and saved["plain"] == len(a) and saved["size"] == len(b)
           and plain["summary"] == filtered["summary"] == report["summary"]
           and not filtered["omitted"] and not plain["omitted"] and len(plain["items"]) == 1
           and filtered["queue"]["selected"] == int(sent) and filtered["queue"]["deferred"] == int(not sent)
           and (not sent or plain["items"] == filtered["items"]), "changed queue or page")
    return side["facts"][c["fact"]], sent, Counter(plainBytes=len(a), queueBytes=len(b),
                                                   nonemptyBytes=len(b) if sent else 0)


def score(packet, rows, models, question, witness):
    scan, reached = account(rows, packet["hits"])
    _check(packet["answers"].keys() == reached, "missing decisions")

    def one(k, c):
        regular = c["group"] == "regular"
        counts = Counter(inputs=1, missing=int(k not in reached))
        counts["regular" if regular else "guards"] += 1
        actual, sent, exact = None, False, False
        if k in reached:
            f, sent, size = check_page(packet["answers"][k], c, question)
            counts.update(size)
            actual = f["comparison"]
            status = f["status"]
            _check(status in ("solved", "unsupported", "exhausted"), "unexpected decision")
            counts[status] += 1
            if status == "solved":
                _check(actual in ("present", "absent", "unreachable") and f["complete"] and not f["reasons"]
                       and f["assumptions"], "inconsistent decision")
                exact = actual == c["expected"] and witness(c, f)
            else:
                _check(actual == "unknown" and not f["complete"] and f["reasons"], "partial answer")
        counts["selected"] += int(sent)
        if regular:
            positive = c["expected"] == "present"
            counts[measure_study._matrix(positive, sent)] += 1
            counts["locate_" + measure_study._matrix(positive, k in reached)] += 1
            counts["unknown" if actual in (None, "unknown") else "exact" if exact else "wrong"] += 1
        else:
            counts["guardFailures"] += int(actual != "unknown" or not sent)
        return counts

    return dict(scan=scan, **{m: measure_study._summarize({k: v for k, v in rows.items() if v["model"] == m}, one)
                              for m in models})
