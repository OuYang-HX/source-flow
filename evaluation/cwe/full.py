"""Full, source-only paired run of the immutable NIST SARD #111 Java archive."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from jstring import __version__

from .measure import MODELED, PROFILES, record, summarize, totals
from .probe import inspect, rule_text, scan
from .suite import open_suite


def _encode(item):
    return (json.dumps(item, separators=(",", ":"), sort_keys=True) + "\n").encode("ascii")


def _batch(z, cases, exe, rule, timing):
    # Neutral names, unchanged original bytes and isolated snapshots. No ZIP
    # paths are used as filesystem paths and no Java artifacts are executed.
    start = perf_counter()
    groups = [{f"F{c.number:05d}_{i}.java": z.read(f.path) for i, f in enumerate(c.files)}
              for c in cases]
    sources = {k: v for group in groups for k, v in group.items()}
    with TemporaryDirectory(dir=rule.parent) as directory:
        root = Path(directory)
        for name, source in sources.items():
            (root / name).write_bytes(source)
        before = perf_counter()
        timing["prepare"] += before - start
        captures = scan(exe, rule, root, sources)
        timing["astGrep"] += perf_counter() - before
    for case, group in zip(cases, groups, strict=True):
        before = perf_counter()
        roots, results = inspect(group, captures)
        split = perf_counter()
        current = record(case, roots, results)
        timing["sourceFlow"] += split - before
        timing["join"] += perf_counter() - split
        yield current


def coverage_csv(report, path):
    by_cwe = report["coverage"]["byCwe"]
    fields = list(sorted(report["coverage"]["total"]))
    metrics = ("reviews", "tp", "fp", "tn", "fn")
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["cwe", "modeled", *fields, *(
            f"{p}_{s}_{k}" for p in PROFILES for s in ("baseline", "combined") for k in metrics)])
        for key in sorted(by_cwe, key=int):
            detail = by_cwe[key]
            writer.writerow([key, int(int(key) in MODELED), *(detail.get(f, 0) for f in fields),
                             *(report["profiles"][p]["byCwe"].get(key, {}).get(s, {}).get(k, "")
                               for p in PROFILES for s in ("baseline", "combined") for k in metrics)])


def run(path: Path, executable: str, output: Path, batch_size: int = 256):
    if not 1 <= batch_size <= 1024:
        raise ValueError("batch size must be 1..1024")
    found = shutil.which(executable)
    if not found:
        raise ValueError("ast-grep executable not found")
    exe = str(Path(found).resolve())
    sg = subprocess.run([exe, "--version"], capture_output=True, text=True,
                        check=True, timeout=20).stdout.strip()
    if not sg.startswith("ast-grep "):
        raise ValueError("expected ast-grep CLI")
    rules = rule_text().encode("utf-8")
    timing, ledger = Counter(), sha256()
    records = []
    output.mkdir(exist_ok=True, parents=True)
    start = perf_counter()
    with open_suite(path) as (archive, cases, meta), TemporaryDirectory() as workspace:
        if meta["out_of_range_flaws"]:
            raise ValueError("invalid manifest lines")
        timing["index"] = perf_counter() - start
        rule = Path(workspace) / "suite.yml"
        rule.write_bytes(rules)
        for offset in range(0, len(cases), batch_size):
            for item in _batch(archive, cases[offset:offset + batch_size], exe, rule, timing):
                if item["number"] != len(records) + 1:
                    raise ValueError("non-contiguous case ledger")
                records.append(item)
                ledger.update(_encode(item))
            if offset == 0 or len(records) // 2000 != offset // 2000 or len(records) == len(cases):
                print(f"Processed {len(records)}/{len(cases)} cases in {perf_counter()-start:.1f}s",
                      file=sys.stderr, flush=True)
    coverage = totals(records)
    if (coverage["total"]["cases"] != meta["manifest_testcases"]
            or coverage["total"]["files"] != meta["java_files"]
            or len(coverage["byCwe"]) != meta["cwes"]):
        raise ValueError("incomplete case or file coverage")
    profiles = {p: summarize(records, p) for p in PROFILES}
    timing["elapsed"] = perf_counter() - start
    report = {
        "schema": 1, "dataset": meta, "batchSize": batch_size, "modeled": sorted(MODELED),
        "engine": {"sourceFlow": __version__, "astGrep": sg, "python": platform.python_version(),
                   "os": platform.system(), "arch": platform.machine(),
                   "treeSitter": version("tree-sitter"), "java": version("tree-sitter-java")},
        "ruleSha256": sha256(rules).hexdigest(), "ledgerSha256": ledger.hexdigest(),
        "coverage": coverage, "profiles": profiles,
        "seconds": {k: round(v, 3) for k, v in timing.items()},
    }
    with (output / "cases.jsonl").open("wb") as fh:
        fh.writelines(_encode(r) for r in records)
    coverage_csv(report, output / "coverage.csv")
    (output / "report.json").write_bytes(_encode(report))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--juliet", type=Path, required=True)
    parser.add_argument("--ast-grep", default=os.environ.get("AST_GREP", "ast-grep"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=256)
    args = parser.parse_args(argv)
    report = run(args.juliet, args.ast_grep, args.out, args.batch_size)
    print(json.dumps({"ledgerSha256": report["ledgerSha256"], "seconds": report["seconds"],
                      "coverage": report["coverage"]["total"],
                      "scenarios": {p: report["profiles"][p]["overall"] for p in PROFILES}},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
