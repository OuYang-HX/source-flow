"""Replay two fixed classroom families through ast-grep and optional facts."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from jstring import Inspector
from evaluation.cwe.experiment import _span
from . import anchor_rules, initialization, numeric_conversions

FACTS = ("initialization", "conversions")
_RULES_HASH = "b3a7582047364fa09fa97f8de201f837cadfc3b28a45803e957c130b1d162da4"
INPUTS = {
    "initialization": "7544087cf61f363663ff78096185d26ba1c0c1a357c82cae7f05900ceb649eb3",
    "conversions": "c1289a2250cbaea561cc6b9b20d139cfa0a4d7bd6f73300e948f19bb8efd6184",
}


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _population(fact):
    if fact == "initialization":
        for ext, _, marked, states in initialization.fixtures():
            if marked.count("@") != 1:
                raise ValueError("ambiguous selected read")
            i = marked.index("@")
            raw = marked.replace("@", "")
            if not raw.isascii() or not raw[i:i + 3].isidentifier():
                raise ValueError("unexpected read token")
            ready = initialization.expected(states)[2]
            yield ext, raw, i, i + 3, None if ready is None else not ready
    elif fact == "conversions":
        for row in numeric_conversions.cases():
            file, text, lo, hi = row["query"]
            label = row["expected"]
            yield file.rsplit(".", 1)[1], text, lo, hi, None if label is None else label["preservation"] != "all"
    else:
        raise ValueError("unknown classroom cohort")


def _pack(fact, suffixes):
    rules = [anchor_rules.render(ext, fact) for ext in sorted(suffixes)]
    markers = [anchor_rules.marker(ext) for ext in sorted(suffixes)]
    return "---\n".join(rules).encode(), "---\n".join(rules + markers).encode()


def _scan(exe, sources, pack):
    with TemporaryDirectory() as tmp:
        rules = Path(tmp, "rules.yml")
        rules.write_bytes(pack)
        root = Path(tmp, "classroom")
        root.mkdir()
        for name, raw in sources.items():
            (root / name).write_bytes(raw)
        args = [exe, "scan", "--rule", str(rules.resolve()), "--json=stream", "--threads", "1",
                "--no-ignore", "global", "--no-ignore", "parent", "."]
        out = subprocess.run(args, cwd=root, capture_output=True, timeout=180)
        if out.returncode:
            raise ValueError(out.stderr.decode(errors="replace") or "classroom scan failed")
    return out.stdout


def _hits(fact, sources, stream):
    seen, hits = set(), {name: set() for name in sources}
    for encoded in stream.splitlines():
        row = json.loads(encoded)
        file = row["file"].replace("\\", "/").removeprefix("./")
        ext = file.rsplit(".", 1)[-1]
        if (file not in sources or row["severity"] != "info" or
                row["language"] != anchor_rules.LANGUAGES[ext][0]):
            raise ValueError("unexpected classroom scan output")
        span = _span(row, sources[file])
        if row["ruleId"] == f"function-{ext}":
            if file in seen:
                raise ValueError("duplicate transport marker")
            seen.add(file)
        elif row["ruleId"] == f"{fact}-{ext}" and span not in hits[file]:
            hits[file].add(span)
        else:
            raise ValueError("duplicate or unexpected selector")
    if seen != sources.keys():
        raise ValueError("missing classroom input")
    return {file: sorted(spans) for file, spans in hits.items()}


def _decision(fact, answer):
    if answer.get("complete") is not True or answer.get("reasons") != []:
        return "unknown"
    if fact == "initialization":
        ready = answer.get("definitelyInitialized")
        if type(ready) is bool and len(answer.get("selectedUses", [])) == 1:
            return "remove" if ready else "keep"
    if fact == "conversions":
        verdict = answer.get("preservation")
        if verdict in ("all", "none", "some"):
            return "remove" if verdict == "all" else "keep"
    return "unknown"


def _predict(fact, sources, sites):
    # Isolate each educational function. Do not introduce cross-file
    # declarations by putting duplicate toy modules in the same snapshot.
    results = {}
    for name, raw in sources.items():
        if not sites[name]:
            results[name] = {}
            continue
        view = Inspector({name: raw})
        output = view.at_many(name, sites[name], facts=fact)
        decisions = {}
        for span, answer in zip(sites[name], output, strict=True):
            if answer.get("byteOffset") != dict(start=span[0], end=span[1]):
                raise ValueError("inconsistent analysis location")
            record = answer["facts"][fact]
            if "no exact node" in record["reasons"]:
                raise ValueError("parser disagreement")
            decisions[span] = _decision(fact, record)
        results[name] = decisions
    return results


def _score(label, action):
    if action not in {"remove", "keep", "miss", "unknown"}:
        raise ValueError("unrecognized action")
    counts = Counter(total=1, syntaxHit=int(action != "miss"), unknown=int(action == "unknown"))
    if label is None:
        counts.update(boundary=1, boundaryHit=int(action != "miss"), boundaryRemoved=int(action == "remove"))
    elif label is True:
        counts.update(positive=1, syntaxMiss=int(action == "miss"), addedMiss=int(action == "remove"),
                      positiveReview=int(action in {"keep", "unknown"}))
    elif label is False:
        counts.update(negative=1, syntaxNegativeReview=int(action != "miss"),
                      negativeReview=int(action in {"keep", "unknown"}))
    else:
        raise ValueError("unrecognized label")
    return counts


def _aggregate(rows):
    all_rows, unique = defaultdict(Counter), defaultdict(Counter)
    seen = {}
    for ext, key, label, action, others in rows:
        counts = _score(label, action)
        counts.update(otherUnscored=others)
        all_rows[ext].update(counts)
        if key not in seen:
            unique[ext].update(counts)
            seen[key] = (label, action)
        elif seen[key] != (label, action):
            raise ValueError("inconsistent repeated exercise")
    return dict(allRows=all_rows, unique=unique, decisionSha256=_digest(rows))


def experiment(fact, exe, directory, timings):
    cohort = list(_population(fact))
    if _digest(cohort) != INPUTS[fact]:
        raise ValueError("fixed classroom cohort changed")
    sources = {f"X{i:05d}.{ext}": text.encode() for i, (ext, text, *_) in enumerate(cohort)}
    rules, pack = _pack(fact, {ext for ext, *_ in cohort})
    before = perf_counter()
    stream = _scan(exe, sources, pack)
    scan = perf_counter()
    hits = _hits(fact, sources, stream)
    ready = perf_counter()
    answers = _predict(fact, sources, hits)
    done = perf_counter()
    rows = []
    for (ext, text, lo, hi, label), name in zip(cohort, sources, strict=True):
        key = _digest([ext, text, lo, hi])
        result = answers[name]
        rows.append((ext, key, label, result.get((lo, hi), "miss"), len(result) - int((lo, hi) in result)))
    if directory:
        (directory / f"{fact}.yml").write_bytes(rules)
        (directory / f"{fact}.jsonl").write_bytes(
            b"".join(json.dumps(row).encode() + b"\n" for row in rows))
    timings[fact] = dict(scanMs=round(1000*(scan-before), 2), transportMs=round(1000*(ready-scan), 2),
                         inspectMs=round(1000*(done-ready), 2))
    return dict(inputSha256=_digest(cohort), ruleSha256=sha256(rules).hexdigest(),
                packSha256=sha256(pack).hexdigest(), captureSha256=_digest(hits), **_aggregate(rows))


def run(executable, directory=None):
    exe = shutil.which(executable)
    if not exe:
        raise ValueError("ast-grep unavailable")
    version = subprocess.check_output([exe, "--version"], timeout=15, text=True).strip()
    if version != "ast-grep 0.51.4":
        raise ValueError("expected ast-grep 0.51.4")
    module = Path(anchor_rules.__file__).read_text(encoding="utf-8")
    if sha256(module.encode()).hexdigest() != _RULES_HASH:
        raise ValueError("selector definitions changed")
    timings = {}
    results = {fact: experiment(fact, str(Path(exe).resolve()), directory, timings) for fact in FACTS}
    return dict(schema=1, astGrep=version, selectorsSha256=_RULES_HASH, results=results), timings


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        args.out.mkdir(exist_ok=True, parents=True)
        report, times = run(os.environ.get("AST_GREP", "ast-grep"), args.out)
        (args.out / "anchors.json").write_bytes((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    print(json.dumps(times, sort_keys=True))
    return int(any(row.get("addedMiss", 0) or row.get("boundaryRemoved", 0)
                   for cohort in report["results"].values() for row in cohort["allRows"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
