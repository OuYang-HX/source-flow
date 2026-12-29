"""Paired, source-only measurements on the fixed Juliet Java teaching subset.

The two rule sets see the same Java bytes. Only the scoring step uses labels.
A finding here means "keep for review", not a runtime or security verdict.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from jstring import Inspector, __version__
from jstring.structure import enclosing

from .juliet import Case, load_juliet
from .scoring import Sample, score

RULES = Path(__file__).parent / "rules"
PROFILES = ("basic", "guarded")
RULE_IDS = {"juliet-369": 369, "juliet-476": 476}


@dataclass(frozen=True, order=True)
class Site:
    file: str
    cwe: int
    start: int
    end: int


@dataclass(frozen=True)
class Decision:
    method_start: int
    signal: str
    action: str


def _span(item: dict, source: bytes) -> tuple[int, int]:
    span = item["range"]["byteOffset"]
    start, end = span["start"], span["end"]
    if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(source)
            or source[start:end] != item["text"].encode("utf-8")):
        raise ValueError("ast-grep range does not match the input bytes")
    return start, end


def read_sites(stream: bytes, sources: dict[str, bytes]) -> tuple[Site, ...]:
    """Use the operand's exact byte range, never a line search or a label."""
    sites = set()
    for line in stream.splitlines():
        row = json.loads(line)
        try:
            file = row["file"].replace("\\", "/").removeprefix("./")
            if file not in sources or row["ruleId"] not in RULE_IDS or row["language"] != "Java":
                raise ValueError("unexpected file, rule or language from ast-grep")
            src = sources[file]
            lo, hi = _span(row, src)
            start, end = _span(row["metaVariables"]["single"]["V"], src)
        except (KeyError, AttributeError, TypeError) as exc:
            raise ValueError("invalid ast-grep record or missing capture V") from exc
        if not lo <= start < end <= hi:
            raise ValueError("capture V outside its match")
        site = Site(file, RULE_IDS[row["ruleId"]], start, end)
        if site in sites:
            raise ValueError("duplicate rule and capture position")
        sites.add(site)
    return tuple(sorted(sites))


def disposition(cwe: int, facts: dict) -> str:
    """Proof from this capture only. Never infer safety from a missing result."""
    state = facts.get("state", {})
    limits = facts.get("constraints", {})
    if cwe == 369:
        if state.get("complete") is True:
            value = state.get("value")
            if state.get("kind") == "integer" and type(value) is int:
                return "drop:nonzero" if value else "keep:zero"
            if (state.get("kind") == "finite" and state.get("elementKind") == "integer"
                    and isinstance(value, list) and value and all(type(v) is int for v in value)):
                return "keep:includes-zero" if 0 in value else "drop:finite-nonzero"
        if limits.get("complete") is True and limits.get("kind") == "integer":
            bounds = limits.get("interval") or {}
            low, high = bounds.get("lower"), bounds.get("upper")
            if any(bound is not None and type(bound) is not int for bound in (low, high)):
                return "keep:unknown"
            if low is not None and high is not None and low > high:
                return "keep:unknown"
            if (low is not None and low > 0) or (high is not None and high < 0):
                return "drop:interval"
    elif cwe == 476:
        if limits.get("complete") is True:
            if limits.get("nullness") == "non-null":
                return "drop:non-null"
            if limits.get("nullness") == "null":
                return "keep:null"
    else:
        raise ValueError("unsupported Juliet experiment")
    return "keep:unknown"


def inspect_sites(sources: dict[str, bytes], sites: tuple[Site, ...]) -> dict[Site, Decision]:
    """Charge for a new Inspector and batch only the matched files per run."""
    groups = defaultdict(list)
    for site in sites:
        groups[site.file].append(site)
    view = Inspector({file: sources[file] for file in groups})
    observations = {}
    counts = Counter()
    for file, selections in groups.items():
        bounds = [(s.start, s.end) for s in selections]
        rows = view.at_many(file, bounds, facts="state,constraints")
        for site, item in zip(selections, rows, strict=True):
            if item.get("byteOffset") != {"start": site.start, "end": site.end}:
                raise ValueError("capture does not select an exact syntax node")
            method = enclosing(view.evaluator.exact_node(file, site.start, site.end))
            if method is None or method.type != "method_declaration":
                raise ValueError("capture outside a Juliet method")
            key = (site.file, site.cwe, method.start_byte)
            counts[key] += 1
            observations[site] = key, disposition(site.cwe, item["facts"])
    # This benchmark assigns a single decision to the method. Several uses
    # can have a relation (e.g. check-after-use) that no single value answers.
    result = {}
    for site, (key, signal) in observations.items():
        defer = counts[key] > 1 and signal.startswith("drop:")
        result[site] = Decision(key[2], signal, "keep:multi-site" if defer else signal)
    return result


def _scan(exe: str, yaml: str, root: Path, sources: dict[str, bytes]) -> tuple[Site, ...]:
    # This directory contains only the verified fixtures, with neutral filenames.
    args = [exe, "scan", "--inline-rules", yaml, "--json=stream", "--threads", "1",
            "--no-ignore", "global", "--no-ignore", "parent", "."]
    output = subprocess.run(args, cwd=root, capture_output=True, timeout=120)
    if output.returncode:
        raise ValueError(output.stderr.decode(errors="replace") or "ast-grep scan failed")
    return read_sites(output.stdout, sources)


def _measure(exe, rules, root, sources, rounds):
    runs = {profile: [] for profile in rules}
    reference = {}
    for index in range(rounds + 1):
        # One warm-up. Alternate the two baselines to distribute order effects.
        for profile in (list(rules) if index % 2 else list(reversed(rules))):
            start = perf_counter_ns()
            sites = _scan(exe, rules[profile], root, sources)
            scan = perf_counter_ns()
            outcomes = inspect_sites(sources, sites)
            end = perf_counter_ns()
            if index == 0:
                reference[profile] = outcomes
            else:
                if outcomes != reference[profile]:
                    raise ValueError(f"non-reproducible captures or decisions in {profile}")
                runs[profile].append((scan - start, end - scan, end - start))
    if any(site not in reference["basic"] or reference["basic"][site].signal != item.signal
           for site, item in reference["guarded"].items()):
        raise ValueError("guarded captures or decisions diverged from the common baseline")
    timings = {}
    for profile, series in runs.items():
        labels = ("astGrep", "sourceFlow", "combined")
        columns = zip(*series, strict=True)
        timings[profile] = {k: round(median(v) / 1e6, 3) for k, v in zip(labels, columns, strict=True)}
    return reference, timings


def _line(case: Case, site: Site) -> int:
    return case.source.count(b"\n", 0, site.start) + 1


def evaluate(cases: list[Case], names: dict[str, str], decisions: dict[Site, Decision], *,
             details=False) -> dict:
    """Join completed predictions to their ground truth, including zero-hit methods."""
    grouped = defaultdict(list)
    for site, item in sorted(decisions.items()):
        grouped[site.file, item.method_start].append((site, item))

    rows, unprotected, detail = [], [], []
    overlaps = Counter(baselineMethods=0, baselineLines=0, combinedMethods=0, combinedLines=0)
    misses, lost = [], []
    digest = sha256()
    for case in cases:
        key = f"{case.cwe}/{case.family}/{case.variant}/{case.method}"
        matched = grouped.pop((names[case.file], case.start), [])
        for site, _ in matched:
            if site.cwe != case.cwe or not case.start <= site.start < site.end <= case.end:
                raise ValueError("capture outside its expected method or category")
        kept = [(s, v) for s, v in matched if v.action.startswith("keep:")]
        naive = [(s, v) for s, v in matched if v.signal.startswith("keep:")]
        inputs = (key, case.cwe, case.family, case.variant, case.label, len(matched))
        rows.append(Sample(*inputs, len(kept)))
        unprotected.append(Sample(*inputs, len(naive)))
        if case.label:
            if not kept:
                misses.append(key)
            if matched and not naive:
                lost.append(key)
            for name, group in (("baseline", matched), ("combined", kept)):
                marks = set(case.flaw_lines).intersection(_line(case, s) for s, _ in group)
                overlaps[name + "Methods"] += bool(marks)
                overlaps[name + "Lines"] += len(marks)

        record = {
            "key": key, "label": case.label, "flawLines": sorted(case.flaw_lines),
            "sites": [{"line": _line(case, s), "start": s.start, "end": s.end,
                       "signal": v.signal, "action": v.action} for s, v in matched],
        }
        digest.update((json.dumps(record, sort_keys=True) + "\n").encode())
        if details:
            detail.append(record)

    if grouped:
        raise ValueError("unscored captures outside the selected methods")
    raw = score(unprotected)
    result = {
        **score(rows),
        "pointOnly": {"overall": raw["overall"], "byCwe": raw["byCwe"], "lostPositiveKeys": lost},
        "missedPositiveKeys": misses,
        "manifestOverlap": dict(overlaps),
        "signals": dict(sorted(Counter(d.signal for d in decisions.values()).items())),
        "actions": dict(sorted(Counter(d.action for d in decisions.values()).items())),
        "ledgerSha256": digest.hexdigest(),
    }
    if details:
        result["methods"] = detail
    return result


def _benchmark(exe, rules, sources, rounds):
    with TemporaryDirectory(prefix="juliet-java-") as work:
        root = Path(work)
        for file, src in sources.items():
            (root / file).write_bytes(src)
        return _measure(exe, rules, root, sources, rounds)


def experiment(archive: Path, exe: str, *, rounds=7, details=False) -> dict:
    if type(rounds) is not int or rounds < 1:
        raise ValueError("rounds must be positive")
    resolved = shutil.which(exe)
    if not resolved:
        raise ValueError("ast-grep executable not found")
    exe = str(Path(resolved).resolve())
    cases, stats = load_juliet(archive)
    version = subprocess.run([exe, "--version"], check=True, capture_output=True,
                             text=True, timeout=20).stdout.strip()
    if not version.startswith("ast-grep "):
        raise ValueError("expected the ast-grep CLI")
    rules = {p: (RULES / f"{p}.yml").read_text(encoding="utf-8") for p in PROFILES}
    names = {file: f"Fixture{i:04d}.java" for i, file in enumerate(sorted({c.file for c in cases}))}
    sources = {names[c.file]: c.source for c in cases}
    observations, timing = _benchmark(exe, rules, sources, rounds)
    # A second, small timing batch. Pick one file per template by a stable
    # digest of its path, independently of labels, matches and solver output.
    families = defaultdict(set)
    for case in cases:
        families[case.family].add(case.file)
    subset = [min(group, key=lambda file: sha256(file.encode()).digest()) for group in families.values()]
    small = {names[file]: sources[names[file]] for file in sorted(subset)}
    partial, quick = _benchmark(exe, rules, small, rounds)
    for p in PROFILES:
        if partial[p] != {s: v for s, v in observations[p].items() if s.file in small}:
            raise ValueError("batch context changed results for self-contained examples")
    return {
        "version": 1, "dataset": stats,
        "engine": {"sourceFlow": __version__, "astGrep": version, "threads": 1},
        "rulesSha256": {p: sha256(rules[p].encode()).hexdigest() for p in PROFILES},
        "profiles": {p: evaluate(cases, names, observations[p], details=details) for p in PROFILES},
        "timing": {
            "warmup": 1, "rounds": rounds, "medianMs": timing,
            "small": {"files": len(small), "sites": {p: len(partial[p]) for p in PROFILES},
                      "medianMs": quick},
        },
    }
