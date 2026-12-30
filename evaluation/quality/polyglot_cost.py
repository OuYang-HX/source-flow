"""End-to-end measurements on the unchanged polyglot TITLE demonstration."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = Path("examples/polyglot")
BASE = "2d0fd2c077a9a58f482d9f1014778893aa1d6777e1c0bbca3e06d3f3bc66df82"
LOCK = "9083ef4a3fd7151b2001b95a12030c008006a03768ae899cf86f1f6f378d4547"
ROUNDS = 24
GROUPS = ("c", "cpp", "ets", "go", "java", "js", "py", "rs", "sql", "ts", "tsx", "mixed")
ARMS = ("scan", "annotate", "pipe", "resident")
CONTROLS = ("python", "cliImport", "sgVersion")
# Original TITLE capture offsets, rule language and hand-checked value sets.
# Empty tuples are unknown controls. An unknown answer also needs a reason.
_BRIEF = ("今日简报",)
EXPECTED = {
    "c": ("C", [(102, 107, _BRIEF)]),
    "cpp": ("Cpp", [(136, 141, _BRIEF)]),
    "ets": ("arkts", [(145, 163, _BRIEF), (176, 189, ())]),
    "go": ("Go", [(162, 167, ("今日简报", "今日详情"))]),
    "java": ("Java", [(114, 131, _BRIEF)]),
    "js": ("JavaScript", [(56, 74, _BRIEF)]),
    "py": ("Python", [(47, 65, _BRIEF)]),
    "rs": ("Rust", [(88, 93, _BRIEF)]),
    "sql": ("sql", [(7, 27, _BRIEF), (45, 94, ("小窗", "全屏")), (126, 138, ())]),
    "ts": ("TypeScript", [(104, 109, _BRIEF)]),
    "tsx": ("Tsx", [(68, 86, _BRIEF)]),
}


def _bytes(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def _sha(raw):
    return sha256(raw).hexdigest()


def _check(ok, msg):
    if not ok:
        raise ValueError(msg)


def _save(out, key, value):
    with (out / (key + ".json")).open("xb") as f:
        f.write(_bytes(value))


def _read(raw):
    return [json.loads(line) for line in raw.splitlines() if line]


def _range(row):
    b = row["range"]["byteOffset"]
    return b["start"], b["end"]


def _title(row):
    return row["metaVariables"]["single"]["TITLE"]


def _identity(row):
    return (row["file"], row["ruleId"], row["language"], *_range(row), *_range(_title(row)))


def _values(row):
    ext = row["file"].split(".")[-1]
    return next(v for a, b, v in EXPECTED[ext][1] if (a, b) == _range(_title(row)))


def _kind(values):
    return "unknown" if not values else "constant" if len(values) == 1 else "finite"


def _locations(rows):
    return [
        {"site": list(_identity(row)), "values": list(_values(row)), "kind": _kind(_values(row))}
        for row in rows
    ]


def _inputs():
    folder = ROOT / EXAMPLE
    texts = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in sorted((folder / "src").glob("*"))}
    _check(list(texts) == [f"examples/polyglot/src/ui.{s}" for s in GROUPS[:-1]], "unexpected sources")
    stream = (folder / "matches.ndjson").read_bytes()
    lines = stream.splitlines(keepends=True)
    rows = _read(stream)
    _check(len(lines) == len(rows) == 14, "different TITLE count")
    for file, data in texts.items():
        ext = file.split(".")[-1]
        lang, expected = EXPECTED[ext]
        records = [row for row in rows if row["file"] == file]
        _check(
            [_range(_title(r)) for r in records] == [(a, b) for a, b, _ in expected], "changed expression"
        )
        for r in records:
            _check(
                r["language"] == lang and r["ruleId"] == "label-" + lang.lower(), "different example rule"
            )
            for t in (r, _title(r)):
                a, b = _range(t)
                _check(
                    0 <= a < b <= len(data) and t["text"].encode() == data[a:b],
                    "not a source-aligned range",
                )
            x, y = _range(r)
            _check(x <= a < b <= y, "capture outside the match")
    batches = {}
    for group in GROUPS:
        chunk = {k: v for k, v in texts.items() if group == "mixed" or k.endswith("." + group)}
        records = [line for line, r in zip(lines, rows, strict=True) if r["file"] in chunk]
        batches[group] = (chunk, records)
    return batches


def _registration():
    from evaluation.cwe.grammars import ARCHIVES

    groups = {}
    for language, (files, lines) in _inputs().items():
        raw = b"".join(lines)
        groups[language] = dict(
            files=len(files),
            sourceBytes=sum(map(len, files.values())),
            sources={file: _sha(data) for file, data in files.items()},
            records=len(lines),
            ndjsonBytes=len(raw),
            ndjsonSha=_sha(raw),
            labels=_locations(_read(raw)),
        )
    path = ROOT / EXAMPLE
    hashes = {
        k: _sha((path / k).read_bytes()) for k in ("sgconfig.yml", "rules/labels.yml", "matches.ndjson")
    }
    return dict(
        version=1,
        base=BASE,
        groups=groups,
        example=hashes,
        grammarPackages={k: v[1] for k, v in ARCHIVES.items()},
        scanner="ast-grep 0.51.4",
        rounds=ROUNDS,
        warmup=1,
        arms=list(ARMS),
        controls=list(CONTROLS),
        percentile="nearest-rank-p95",
    )


def manifest():
    result = _registration()
    _check(_sha(_bytes(result)) == LOCK, "changed public polyglot fixture or benchmark registration")
    return result


def _cycle(items, offset, reverse):
    t = offset % len(items)
    order = list(items[t:] + items[:t])
    return order[::-1] if reverse else order


def schedule():
    """Adjacent rounds traverse exactly opposite permutations."""
    for r in range(-1, ROUNDS):
        j = max(r, 0) // 2
        reverse = r >= 0 and r % 2 == 1
        sets = _cycle(GROUPS, j, reverse)
        controls = _cycle(CONTROLS, j, reverse)
        starts = [(None, [k]) for k in controls]
        jobs = [(g, _cycle(ARMS, j + GROUPS.index(g), reverse)) for g in sets]
        for group, steps in (jobs + starts if reverse else starts + jobs):
            yield dict(round=r, group=group, order=steps, reverse=reverse)


def _agree(value, wanted):
    if not isinstance(value, dict) or value.get("kind") != _kind(wanted):
        return False
    if value.get("values") != list(wanted) or "reason" not in value:
        return False
    reason = value["reason"]
    return reason is None if wanted else type(reason) is str and bool(reason.strip())


def audit(rows, original, *, kind):
    """Keep each missing, extra and mismatched response in the denominator."""
    expected = {_identity(r): r for r in original}
    count = Counter(
        expected=len(expected),
        received=len(rows),
        missing=0,
        extra=0,
        drift=0,
        wrongValue=0,
        matched=0,
        wrongOrder=0,
    )
    if kind in ("first", "repeat"):
        values = rows
        count["missing"] = max(0, len(original) - len(values))
        count["extra"] = max(0, len(values) - len(original))
        pairs = zip(values, original)
    else:
        used = set()
        pairs = []
        keys = []
        for r in rows:
            try:
                key = _identity(r)
                keys.append(key)
                if key not in expected or key in used:
                    count["extra"] += 1
                    continue
                used.add(key)
            except (TypeError, KeyError):
                count["extra"] += 1
                continue
            row = dict(r)
            value = row.pop("stringValue", None) if kind != "scan" else None
            if _bytes(row) != _bytes(expected[key]):
                count["drift"] += 1
                continue
            if kind == "scan":
                count["matched"] += 1
            else:
                pairs.append((value, expected[key]))
        count["missing"] = len(expected) - len(used)
        if kind in ("annotate", "service") and keys != list(expected):
            count["wrongOrder"] += 1
    for value, ref in pairs:
        if _agree(value, _values(ref)):
            count["matched"] += 1
            count[_kind(_values(ref))] += 1
        else:
            count["wrongValue"] += 1
    return dict(count)


def _quantiles(ns):
    _check(ns and all(type(t) is int and t >= 0 for t in ns), "bad timing sample")
    v = sorted(ns)
    return dict(
        n=len(v), median=median(v), p95=v[(95 * len(v) + 99) // 100 - 1], minimum=v[0], maximum=v[-1]
    )


def _prepare(temp):
    from evaluation.cwe.grammars import _library

    exe = shutil.which(os.environ.get("AST_GREP", "ast-grep"))
    _check(exe, "ast-grep is required")
    _check(
        subprocess.check_output([exe, "--version"], timeout=10).strip() == b"ast-grep 0.51.4",
        "scanner version",
    )
    base = ROOT / EXAMPLE
    (temp / "rules").mkdir()
    (temp / "rules" / "labels.yml").write_bytes((base / "rules" / "labels.yml").read_bytes())
    config = (base / "sgconfig.yml").read_text()
    libraries = {}
    for tag in ("arkts", "sql"):
        raw = _library(tag, os.environ["CWE_GRAMMARS"])
        path = tag + ".node"
        (temp / path).write_bytes(raw)
        libraries[tag] = _sha(raw)
        old = "../../vendor/ast-grep/" + tag + ".dylib"
        _check(config.count(old) == 1, "unexpected grammar configuration")
        config = config.replace(old, "./" + path)
    target = temp / "sgconfig.yml"
    target.write_text(config)
    scan = [
        exe,
        "--custom-languages",
        "allow",
        "scan",
        "--config",
        str(target),
        "--json=stream",
        "--threads",
        "1",
        "--no-ignore",
        "global",
        "--no-ignore",
        "parent",
    ]
    versions = dict(
        python=platform.python_version(),
        system=platform.system(),
        machine=platform.machine(),
        scanner=_sha(Path(exe).read_bytes()),
        libraries=libraries,
        config=_sha(config.encode()),
        projectPyc=sum(1 for p in (ROOT / "jstring").rglob("*.pyc")),
        affinitySize=len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
    )
    return scan, versions


def _run(command, raw=None):
    start = perf_counter_ns()
    p = subprocess.run(command, input=raw, capture_output=True, timeout=45, cwd=ROOT)
    ns = perf_counter_ns() - start
    return ns, p.stdout, [p.returncode], _sha(p.stderr)


def _pipe(scan, annotate):
    # A real OS pipe, no shell, no intermediate JSON roundtrip.
    with TemporaryFile() as stderr:
        start = perf_counter_ns()
        with subprocess.Popen(scan, stdout=subprocess.PIPE, stderr=stderr, cwd=ROOT) as left:
            try:
                right = subprocess.run(
                    annotate, stdin=left.stdout, capture_output=True, timeout=45, cwd=ROOT
                )
            finally:
                left.stdout.close()
            left.wait(timeout=45)
        ns = perf_counter_ns() - start
        stderr.seek(0)
        return ns, right.stdout, [left.returncode, right.returncode], _sha(stderr.read() + right.stderr)


def _resident(files, raw):
    from jstring import Evaluator
    from jstring.cli import _annotate

    sources = {str(ROOT / k): v for k, v in files.items()}
    spans = defaultdict(list)
    for r in _read(raw):
        item = _title(r)
        spans[str(ROOT / r["file"])].append((*_range(item), item["text"]))
    start = perf_counter_ns()
    view = Evaluator(sources)
    result = dict(snapshotNs=perf_counter_ns() - start)
    for key in ("first", "repeat"):
        start = perf_counter_ns()
        answers = [v for file, items in spans.items() for v in view.at_many(file, items)]
        ns = perf_counter_ns() - start
        result[key] = (ns, _bytes([v.to_dict() for v in answers]), [], None)
    start = perf_counter_ns()
    stream = StringIO(raw.decode())
    data = b"".join(
        (json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n").encode()
        for row in _annotate(stream, "TITLE", sources, view)
    )
    result["service"] = (perf_counter_ns() - start, data, [], None)
    return result


def _record(payload, bodies):
    ns, raw, exit_codes, error = payload
    body = _sha(raw)
    text = raw.decode()
    _check(
        not any(marker in text for marker in ("/home/", "/Users/", "/tmp/")), "unexpected absolute output"
    )
    bodies.setdefault(body, text)
    return dict(ns=ns, sha=body, codes=exit_codes, stderr=error)


def _observe(step, batches, scan, bodies):
    group, order = step["group"], step["order"]
    python = [sys.executable, "-B"]
    if group is None:
        commands = {
            "python": python + ["-c", "pass"],
            "cliImport": python + ["-c", "from jstring.cli import main"],
            "sgVersion": [scan[0], "--version"],
        }
        return {order[0]: _record(_run(commands[order[0]]), bodies)}
    files, lines = batches[group]
    if step["reverse"]:
        files = dict(reversed(list(files.items())))
        lines = lines[::-1]
    data = b"".join(lines)
    command = scan + ([str(EXAMPLE / "src")] if group == "mixed" else list(files))
    args = python + ["-m", "jstring", "annotate", "--capture", "TITLE", *files]
    result = {}
    for arm in order:
        if arm == "scan":
            result[arm] = _record(_run(command), bodies)
        elif arm == "annotate":
            result[arm] = _record(_run(args, data), bodies)
        elif arm == "pipe":
            result[arm] = _record(_pipe(command, args), bodies)
        else:
            memory = _resident(files, data)
            result["snapshotNs"] = memory.pop("snapshotNs")
            result.update({k: _record(v, bodies) for k, v in memory.items()})
    return result


def _opposite(pairs):
    return dict(
        all=_quantiles([v for _, v in pairs]),
        forward=_quantiles([v for rev, v in pairs if not rev]),
        reverse=_quantiles([v for rev, v in pairs if rev]),
    )


def summarize(data, bodies):
    batches = _inputs()
    measured, control, accuracy = (
        defaultdict(lambda: defaultdict(list)),
        defaultdict(list),
        defaultdict(Counter),
    )
    series = defaultdict(Counter)
    outputs = defaultdict(set)
    seen = set()
    all_diagnostics = Counter()
    for row, step in zip(data, schedule(), strict=True):
        _check(step == row["step"], "different collection order")
        group, rev, round_ = step["group"], step["reverse"], step["round"]
        measurements = row["samples"]
        if group is None:
            _check(list(measurements) == step["order"], "missing startup timing")
        else:
            _check(
                set(measurements)
                == {"snapshotNs", "scan", "annotate", "pipe", "first", "repeat", "service"},
                "missing group timing",
            )
            original = _read(b"".join(batches[group][1]))
            if rev:
                original.reverse()
            if round_ >= 0:
                measured[group]["snapshot"].append((rev, measurements["snapshotNs"]))
        for key, m in measurements.items():
            if key == "snapshotNs":
                continue
            raw = bodies[m["sha"]].encode()
            seen.add(m["sha"])
            _check(_sha(raw) == m["sha"], "damaged body")
            if group is None:
                _check(
                    m["codes"] == [0]
                    and (raw.strip() == b"ast-grep 0.51.4" if key == "sgVersion" else not raw),
                    "startup failed",
                )
                if round_ >= 0:
                    control[key].append((rev, m["ns"]))
                continue
            records = json.loads(raw) if key in ("first", "repeat") else _read(raw)
            scores = audit(records, original, kind=key)
            scores["processErrors"] = sum(code != 0 for code in m["codes"])
            scores["stderrEvents"] = int(m["stderr"] not in (None, _sha(b"")))
            for field in (
                "wrongOrder",
                "drift",
                "extra",
                "missing",
                "wrongValue",
                "processErrors",
                "stderrEvents",
            ):
                all_diagnostics[field] += scores[field]
            if round_ < 0:
                continue
            accuracy[group, key].update(scores)
            measured[group][key].append((rev, m["ns"]))
            outputs[group, key].add(m["sha"])
            if key == "pipe":
                series[round_]["mixed" if group == "mixed" else "singles"] += m["ns"]
    _check(bodies.keys() == seen, "unlinked results")
    groups = {}
    for group in GROUPS:
        times = {k: _opposite(rows) for k, rows in measured[group].items()}
        scores = {
            k: dict(accuracy[group, k], rawVariants=len(outputs[group, k]))
            for k in times
            if k != "snapshot"
        }
        groups[group] = dict(timingsNs=times, audit=scores)
    return dict(
        groups=groups,
        startupNs={k: _opposite(v) for k, v in control.items()},
        allDiagnostics=all_diagnostics,
        pairedPipeNs={k: _quantiles([p[k] for p in series.values()]) for k in ("mixed", "singles")},
    )


def run(out):
    from evaluation.cwe.replay import engine_digest

    _check(ROOT == Path.cwd() and engine_digest() == BASE, "run from the frozen engine root")
    task = manifest()
    out.mkdir(parents=True, exist_ok=False)
    _save(out, "manifest", task)
    batches = _inputs()
    bodies, data = {}, []
    with TemporaryDirectory() as tmp:
        scan, environment = _prepare(Path(tmp))
        _save(
            out,
            "environment",
            dict(environment, engine=engine_digest(), protocol=_sha(Path(__file__).read_bytes())),
        )
        with (out / "trials.ndjson").open("xb") as sink:
            for step in schedule():
                sample = dict(step=step, samples=_observe(step, batches, scan, bodies))
                sink.write((json.dumps(sample, sort_keys=True) + "\n").encode())
                sink.flush()
                data.append(sample)
    _save(out, "bodies", bodies)
    _check(engine_digest() == BASE and manifest() == task, "engine or example changed")
    report = summarize(data, bodies)
    _save(out, "summary", report)
    return report["allDiagnostics"]


def verify(out):
    def load(name):
        return json.loads((out / (name + ".json")).read_bytes())

    _check(_bytes(manifest()) == _bytes(load("manifest")), "changed task")
    env = load("environment")
    _check(
        env["engine"] == BASE and env["protocol"] == _sha(Path(__file__).read_bytes()), "different protocol"
    )
    report = summarize(_read((out / "trials.ndjson").read_bytes()), load("bodies"))
    _check(_bytes(report) == _bytes(load("summary")), "different timings or grades")
    return dict(summary=_sha(_bytes(report)), diagnostics=report["allDiagnostics"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("freeze", "run", "verify"))
    cli.add_argument("directory", type=Path)
    args = cli.parse_args()
    if args.action == "freeze":
        args.directory.mkdir(parents=True, exist_ok=False)
        result = manifest()
        _save(args.directory, "manifest", result)
        _save(args.directory, "schedule", list(schedule()))
    elif args.action == "run":
        result = run(args.directory)
    else:
        result = verify(args.directory)
    print(_bytes(result).decode().strip())


if __name__ == "__main__":
    main()
