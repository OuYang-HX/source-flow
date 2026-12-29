"""Synthetic one-method PR workload on Juliet Java 1.3. No vulnerability labels or detection."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from tree_sitter import Parser, Query, QueryCursor

from jstring import __version__
from jstring.languages import grammar
from jstring.review import review

from .experiment import RULES, _span
from .suite import open_suite

_METHODS = Query(grammar("java"), "(method_declaration name: (identifier) body: (block)) @decl")
_RULE = RULES / "methods.yml"
_LOCAL = b" int __julietPrMarker = 0;"


def _methods(parser, source):
    root = parser.parse(source).root_node
    if root.has_error:
        raise ValueError("invalid Java in PR trial")
    methods = QueryCursor(_METHODS).captures(root).get("decl", [])
    return dict(sorted((node.child_by_field_name("name").byte_range, node) for node in methods))


def _select(parser, archive, case):
    for index, member in enumerate(case.files):
        source = archive.read(member.path)
        methods = _methods(parser, source)
        if methods:
            return index, source, methods
    return len(case.files), b"", {}


def _scan(exe, sources):
    # Only the pinned, original head bytes reach the CLI. The simulated base
    # never leaves memory. Neutral filenames avoid platform-specific ZIP paths.
    if not sources:
        return {}
    with TemporaryDirectory(prefix="juliet-pr-") as directory:
        for file, source in sources.items():
            (Path(directory) / file).write_bytes(source)
        args = [exe, "scan", "--rule", str(_RULE.resolve()), "--json=stream", "--threads", "1",
                "--no-ignore", "global", "--no-ignore", "parent", "."]
        result = subprocess.run(args, cwd=directory, capture_output=True, timeout=180)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace") or "ast-grep method scan failed")
    hits = {file: [] for file in sources}
    for line in result.stdout.splitlines():
        row = json.loads(line)
        try:
            file = row["file"].replace("\\", "/").removeprefix("./")
            if row["ruleId"] != "pr-method" or row["language"] != "Java":
                raise ValueError("unexpected method rule or language")
            hits[file].append(_span(row, sources[file]))
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("invalid ast-grep method record") from exc
    return {file: sorted(spans) for file, spans in hits.items()}


def _records(file, methods):
    # A declaration name is not itself a local binding. Select the complete
    # enclosing declaration for each verified name, independently on each side.
    for node in methods.values():
        span = {"text": node.text.decode(),
                "range": {"byteOffset": {"start": node.start_byte, "end": node.end_byte}}}
        yield dict(span, file=file, ruleId="pr-method", metaVariables={"single": {"METHOD": span}})


def _trial(parser, file, number, head, methods, hits):
    if not hits or hits != list(methods):
        raise ValueError(f"ast-grep and Java method names disagree for {file}")
    target = hits[number % len(hits)]
    pos = methods[target].child_by_field_name("body").start_byte + 1
    if b"__julietPrMarker" in head or head[pos-1:pos] != b"{":
        raise ValueError(f"invalid insertion point or marker collision for {file}")
    base = head[:pos] + _LOCAL + head[pos:]
    old = _methods(parser, base)
    if [base[i:j] for i, j in old] != [head[i:j] for i, j in hits]:
        raise ValueError(f"edit changed the method inventory for {file}")
    result = review({file: base}, {file: head}, _records(file, methods),
                    before_records=_records(file, old), captures="METHOD", facts="symbols")
    if result["sourceErrors"] or result["mappingLimited"]:
        raise ValueError(f"review error or mapping limit for {file}")
    # The work queue has one item per head candidate. An unpaired old item
    # has no head coordinate and must never be charged as another candidate.
    decisions = {}
    before_only = 0
    for item in result["items"]:
        if "after" not in item:
            before_only += 1
            continue
        offset = item["after"]["byteOffset"]
        key = offset["start"], offset["end"]
        if key in decisions:
            raise ValueError(f"duplicate review decision for {file}")
        decisions[key] = (item["status"], item["needsReview"])
    if decisions.keys() != {node.byte_range for node in methods.values()}:
        raise ValueError(f"incomplete head decisions for {file}")
    rows = [(i, j, *decisions[methods[i, j].byte_range]) for i, j in hits]
    kept = sum(row[3] for row in rows)
    edited_kept = decisions[methods[target].byte_range][1]
    counts = dict(editedCases=1, candidates=len(rows), needsReview=kept,
                  missedEdits=int(not edited_kept), extraKept=kept - edited_kept,
                  unresolved=sum(row[2] == "unresolved" for row in rows),
                  unpaired=sum(row[2] == "unpaired" for row in rows), beforeOnly=before_only)
    return counts, [target, rows]


def _batch(parser, archive, cases, exe):
    selected = {f"F{case.number:05d}.java": _select(parser, archive, case) for case in cases}
    hits = _scan(exe, {file: src for file, (_, src, methods) in selected.items() if methods})
    for case, (file, (skipped, head, methods)) in zip(cases, selected.items(), strict=True):
        counts = dict(cases=1, caseFallbacks=int(skipped > 0), fileFallbacks=skipped,
                      noCandidateCases=int(not methods))
        details = []
        if methods:
            metrics, details = _trial(parser, file, case.number, head, methods, hits[file])
            counts.update(metrics)
        yield case, counts, [case.number, case.cwe, skipped, details]


def run(path: Path, executable: str, output: Path, batch_size: int = 256):
    if not 1 <= batch_size <= 1024:
        raise ValueError("batch size must be 1..1024")
    resolved = shutil.which(executable)
    if not resolved:
        raise ValueError("ast-grep executable not found")
    exe = str(Path(resolved).resolve())
    version = subprocess.run([exe, "--version"], check=True, capture_output=True,
                             text=True, timeout=20).stdout.strip()
    if not version.startswith("ast-grep "):
        raise ValueError("expected ast-grep CLI")
    parser = Parser(grammar("java"))
    start = perf_counter()
    overall, groups = Counter(), defaultdict(Counter)
    ledger = sha256()
    missing = []
    with open_suite(path) as (archive, cases, meta):
        for offset in range(0, len(cases), batch_size):
            for case, counts, row in _batch(parser, archive, cases[offset:offset + batch_size], exe):
                if counts["noCandidateCases"]:
                    missing.append(case.number)
                overall.update(counts)
                groups[str(case.cwe)].update(counts)
                ledger.update((json.dumps(row, separators=(",", ":")) + "\n").encode())
            if offset == 0 or overall["cases"] // 2000 != offset // 2000:
                print(f"PR trial {overall['cases']}/{len(cases)}", file=sys.stderr, flush=True)
    if (overall["cases"] != meta["manifest_testcases"] or len(groups) != meta["cwes"]
            or overall["editedCases"] + len(missing) != overall["cases"]):
        raise ValueError("incomplete PR case or CWE accounting")
    report = {
        "schema": 1, "dataset": meta, "batchSize": batch_size,
        "task": "Synthetic single-method PR workload only. No vulnerability detection.",
        "comparison": "Paired method declarations, local symbols and enclosing scope consistency",
        "engine": {"sourceFlow": __version__, "astGrep": version, "facts": "symbols"},
        "ruleSha256": sha256(_RULE.read_text(encoding="utf-8").encode()).hexdigest(),
        "ledgerSha256": ledger.hexdigest(), "overall": dict(overall), "byCwe": dict(groups),
        "noCandidateCaseNumbers": missing, "seconds": round(perf_counter() - start, 3),
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "pr.json").write_bytes((json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--juliet", type=Path, required=True)
    parser.add_argument("--ast-grep", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    report = run(args.juliet, args.ast_grep, args.out)
    print(json.dumps({key: report[key] for key in ("ledgerSha256", "overall", "seconds")}, indent=2))


if __name__ == "__main__":
    main()
