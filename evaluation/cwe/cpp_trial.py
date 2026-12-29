"""Replay three frozen C++ syntax lessons on single-file Juliet 1.3 cases (SARD #112)."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from tree_sitter import Parser, Query, QueryCursor

from jstring import __version__
from jstring.languages import grammar

from .experiment import _span
from .native_suite import SHA256, read
from .syntax_checks import load_pairs
from .syntax_trial import _summary

RULE_SHA256 = "4d1609798da885c086988e056ed1b4d520ec65e03ca892b62233a43605d2744f"
TAGS = {"edu-cpp-390-ignored-nan": 390, "edu-cpp-396-catch-exception": 396,
        "edu-cpp-397-throw-exception": 397}
_FUNCTIONS = Query(grammar("cpp"), "(function_definition) @fn")
_MARKER = """id: trial-function
language: Cpp
severity: info
message: Verify function boundaries independently of matches.
rule:
  kind: function_definition
"""


def _profile():
    pairs, packs = load_pairs()
    cpp = [p.id for p in pairs.values() if p.language == "Cpp"]
    docs = dict(zip(cpp, packs["Cpp"], strict=True))
    if any(tag not in docs or pairs[tag].cwe != cwe for tag, cwe in TAGS.items()):
        raise ValueError("missing frozen C++ lesson")
    rules = ("\n---\n".join(docs[tag] for tag in TAGS) + "\n").encode()
    if sha256(rules).hexdigest() != RULE_SHA256:
        raise ValueError("frozen C++ rules changed")
    return rules


def _load(path):
    cases, raw, _ = read(path, "cpp")
    names = [f"F{i:04d}.cpp" for i in range(len(cases))]
    return dict(zip(names, cases, strict=True)), dict(zip(names, raw, strict=True))


def _read(stream, sources):
    """Every file must have the same function spans in both parsers, even for zero hits."""
    markers, hits = defaultdict(list), {name: set() for name in sources}
    for record in stream.splitlines():
        row = json.loads(record)
        try:
            name = row["file"].replace("\\", "/").removeprefix("./")
            tag = row["ruleId"]
            if row["language"] != "Cpp" or row["severity"] != "info":
                raise ValueError("unexpected language or severity")
            lo, hi = _span(row, sources[name])
            if tag == "trial-function":
                markers[name].append((lo, hi))
            elif tag not in TAGS or (lo, hi, tag) in hits[name]:
                raise ValueError("unexpected or duplicate C++ hit")
            else:
                hits[name].add((lo, hi, tag))
        except (KeyError, AttributeError, TypeError) as exc:
            raise ValueError("invalid C++ syntax record") from exc
    parser = Parser(grammar("cpp"))
    roots = {}
    for name, raw in sources.items():
        root = parser.parse(raw).root_node
        functions = QueryCursor(_FUNCTIONS).captures(root).get("fn", [])
        if not functions or sorted(f.byte_range for f in functions) != sorted(markers[name]):
            raise ValueError(f"missing or inconsistent function spans in {name}")
        roots[name] = root, functions
    return roots, {name: sorted(sites) for name, sites in hits.items()}


def _scan(executable, sources, rules):
    found = shutil.which(executable)
    if not found:
        raise ValueError("ast-grep executable not found")
    exe = str(Path(found).resolve())
    version = subprocess.run([exe, "--version"], capture_output=True, check=True,
                             text=True, timeout=15).stdout.strip()
    if version != "ast-grep 0.51.4":
        raise ValueError("use ast-grep 0.51.4 for the C++ syntax trial")
    with TemporaryDirectory() as tmp:
        for name, raw in sources.items():
            (Path(tmp) / name).write_bytes(raw)
        cmd = [exe, "scan", "--inline-rules", rules.decode() + "---\n" + _MARKER,
               "--json=stream", "--threads", "1", "--no-ignore", "global", "--no-ignore", "parent", "."]
        result = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=60)
        if result.returncode:
            raise ValueError(result.stderr.decode(errors="replace") or "C++ syntax trial failed")
    roots, hits = _read(result.stdout, sources)
    return version, roots, hits


def _grade(case, root, functions, hits):
    """Only now use template function names, the case CWE and one-based flaw lines."""
    groups = {}
    for fn in functions:
        decl = fn.child_by_field_name("declarator")
        name = decl.child_by_field_name("declarator").text.decode()
        if re.fullmatch(r"bad|good[1-9][0-9]*", name):
            if name in groups:
                raise ValueError("ambiguous C++ scenario")
            groups[name] = fn
    paired = "bad" in groups and len(groups) > 1
    counts = Counter(cases=1, files=1, parseErrorCases=int(root.has_error),
                     pairedCases=int(paired), unpairedCases=int(not paired),
                     sites=len(hits), otherCweSites=0, outsideSites=0, unpairedSites=0,
                     badSites=0, goodSites=0, bad=0, good=0, badHit=0, goodHit=0,
                     badOnlyCases=0, flawLines=0, flawLinesHit=0)
    matches = {name: [] for name in groups}
    for lo, hi, tag in hits:
        if TAGS[tag] != case.cwe:
            counts["otherCweSites"] += 1
            continue
        owner = next((k for k, fn in groups.items() if fn.start_byte <= lo < hi <= fn.end_byte), None)
        if owner is None:
            counts["outsideSites"] += 1
        elif not paired:
            counts["unpairedSites"] += 1
        else:
            matches[owner].append((lo, hi))
    if paired:
        for name, spans in matches.items():
            label = "bad" if name == "bad" else "good"
            counts[label] += 1
            counts[label + "Hit"] += int(bool(spans))
            counts[label + "Sites"] += len(spans)
        counts["badOnlyCases"] = int(counts["badHit"] and not counts["goodHit"])
        bad, raw = groups["bad"], root.text
        for line in case.files[0].lines:
            if not bad.start_point.row < line <= bad.end_point.row + 1:
                raise ValueError(f"flaw outside positive scenario in case {case.number}")
            counts["flawLines"] += 1
            counts["flawLinesHit"] += int(any(
                raw.count(b"\n", 0, lo) < line <= raw.count(b"\n", 0, hi - 1) + 1
                for lo, hi in matches["bad"]))
    return counts


def run(path: Path, executable: str):
    rules = _profile()
    cases, sources = _load(path)
    version, roots, hits = _scan(executable, sources, rules)
    overall, clean, by_cwe = Counter(), Counter(), defaultdict(Counter)
    ledger, errors, unpaired = sha256(), [], []
    for name, case in cases.items():
        counts = _grade(case, *roots[name], hits[name])
        overall.update(counts)
        by_cwe[str(case.cwe)].update(counts)
        if counts["parseErrorCases"]:
            errors.append(dict(case=case.number, cwe=case.cwe, **counts))
        else:
            clean.update(counts)
        if counts["unpairedCases"]:
            unpaired.append(case.number)
        row = [case.number, case.cwe, case.files[0].lines, hits[name], counts]
        ledger.update((json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode())
    return {
        "schema": 1, "dataset": {"suite": "NIST SARD #112", "archive_sha256": SHA256},
        "task": "Frozen C++ syntax hits on paired bad/goodN scenarios. Only bad has manifest lines.",
        "engine": {"sourceFlow": __version__, "astGrep": version},
        "rules": TAGS, "ruleSha256": RULE_SHA256, "ledgerSha256": ledger.hexdigest(),
        "overall": _summary(overall), "byCwe": {key: _summary(c) for key, c in by_cwe.items()},
        "clean": _summary(clean), "parseErrors": errors, "unpaired": unpaired,
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    if not (path := os.getenv("JULIET_CC_ZIP")):
        cli.error("set JULIET_CC_ZIP to the NIST SARD #112 ZIP")
    try:
        report = run(Path(path), os.getenv("AST_GREP", "ast-grep"))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    print(json.dumps(report["overall"], sort_keys=True))


if __name__ == "__main__":
    main()
