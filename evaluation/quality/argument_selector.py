"""Collect a subset with an explicit argument selector, preserving the historical panel."""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from evaluation.cwe import experiment, grammars
from jstring.review_context import context_json
from .question_panel import _review, account, calls, finite_positions, position
from .replay import _check


def locate(rows, selector):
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
        pack.write_bytes(selector)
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


def collect(rows, question, selector):
    start = perf_counter_ns()
    hits = locate(rows, selector)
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
