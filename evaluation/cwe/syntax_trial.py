"""Measure bundled Java syntax rules on paired scenarios in NIST SARD #111 only."""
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

from tree_sitter import Parser

from jstring import __version__
from jstring.languages import grammar

from .experiment import _span
from .scenarios import scenario_groups
from .suite import open_suite
from .syntax_checks import load_pairs

INITIAL_RULES = "d35c4e73d86d61b2eca8c2129d531af63cb601b2681855bf6eff61e0545afab5"

_MARKER = """id: trial-package
language: Java
severity: info
message: Confirm each Juliet file reached both parsers.
rule:
  kind: package_declaration
"""


def _read(stream, sources, tags):
    """Check byte ranges and one exact package declaration per file, including misses."""
    markers = {}
    hits = {name: set() for name in sources}
    for line in stream.splitlines():
        row = json.loads(line)
        try:
            name = row["file"].replace("\\", "/").removeprefix("./")
            tag = row["ruleId"]
            if row["language"] != "Java" or row["severity"] != "info":
                raise ValueError("unexpected language or severity in syntax trial")
            lo, hi = _span(row, sources[name])
            if tag == "trial-package":
                if name in markers:
                    raise ValueError("repeated package marker")
                markers[name] = lo, hi
            elif tag not in tags or (lo, hi, tag) in hits[name]:
                raise ValueError("unexpected or duplicate syntax hit")
            else:
                hits[name].add((lo, hi, tag))
        except (KeyError, AttributeError, TypeError) as exc:
            raise ValueError("invalid syntax trial record") from exc

    parser = Parser(grammar("java"))
    roots = {}
    for name, raw in sources.items():
        root = parser.parse(raw).root_node
        packages = [n.byte_range for n in root.named_children if n.type == "package_declaration"]
        if root.has_error or packages != [markers.get(name)]:
            raise ValueError(f"invalid Java or mismatched package marker in {name}")
        roots[name] = root
    return roots, {name: sorted(sites) for name, sites in hits.items()}


def _scan(executable, sources, rules, tags):
    """A single scan over unchanged bytes under neutral names, without scenario labels."""
    found = shutil.which(executable)
    if not found:
        raise ValueError("ast-grep executable not found")
    exe = str(Path(found).resolve())
    version = subprocess.run([exe, "--version"], capture_output=True, check=True,
                             text=True, timeout=15).stdout.strip()
    if version != "ast-grep 0.51.4":
        raise ValueError("use ast-grep 0.51.4 for the Java syntax trial")
    with TemporaryDirectory() as directory:
        pack = Path(directory) / "rules.yml"
        pack.write_bytes(rules + b"---\n" + _MARKER.encode())
        root = Path(directory) / "inputs"
        root.mkdir()
        for name, raw in sources.items():
            (root / name).write_bytes(raw)
        cmd = [exe, "scan", "--rule", str(pack.resolve()), "--json=stream", "--threads", "1",
               "--no-ignore", "global", "--no-ignore", "parent", "."]
        result = subprocess.run(cmd, cwd=root, capture_output=True, timeout=180)
        if result.returncode:
            raise ValueError(result.stderr.decode(errors="replace") or "syntax trial scan failed")
    roots, hits = _read(result.stdout, sources, tags)
    return version, roots, hits


def _grade(case, roots, hits, tags):
    """Count a paired scenario once, even across helpers, files or multiple rules."""
    groups = scenario_groups(case, roots)
    paired = "bad" in groups and len(groups) > 1
    owners = {pos: key for key, positions in groups.items() for pos in positions}
    if len(owners) != sum(map(len, groups.values())):
        raise ValueError("ambiguous scenario membership")
    counts = Counter(cases=1, files=len(roots), pairedCases=int(paired), unpairedCases=int(not paired),
                     sites=0, otherCweSites=0, outsideSites=0, unpairedSites=0,
                     badSites=0, goodSites=0, bad=0, good=0, badHit=0, goodHit=0)
    matches = dict.fromkeys(groups, 0)
    for i, (root, sites) in enumerate(zip(roots, hits, strict=True)):
        counts["sites"] += len(sites)
        for lo, hi, tag in sites:
            if tags[tag] != case.cwe:
                counts["otherCweSites"] += 1
                continue
            # The whole span must fit. Never assign a class or field to a nearby entry.
            node = root.descendant_for_byte_range(lo, hi)
            while node and node.type != "method_declaration":
                node = node.parent
            owner = owners.get((i, node.start_byte)) if node else None
            if owner is None:
                counts["outsideSites"] += 1
            else:
                matches[owner] += 1
    for key, sites in matches.items():
        if not paired:
            counts["unpairedSites"] += sites
            continue
        label = "bad" if key == "bad" else "good"
        counts[label] += 1
        counts[label + "Hit"] += int(sites > 0)
        counts[label + "Sites"] += sites
    counts["badOnlyCases"] = int(counts["badHit"] == 1 and counts["goodHit"] == 0)
    return counts, matches


def _summary(counts):
    result = dict(counts)
    for label in ("bad", "good"):
        result[label + "HitRate"] = counts[label + "Hit"] / counts[label] if counts[label] else None
    return result


def _profile(initial=False):
    pairs, packs = load_pairs()
    tags = {p.id: p.cwe for p in pairs.values() if p.language == "Java"}
    docs = packs["Java"]
    if initial:
        # Choose the original IDs in the frozen order. Pack layout and later
        # additions must not silently change the initial cohort.
        original = Path(__file__).with_name("java-initial.txt").read_text("utf-8").splitlines()
        if len(set(original)) != len(original) or not set(original) <= tags.keys():
            raise ValueError("missing or duplicate initial Java rule")
        lookup = dict(zip(tags, docs, strict=True))
        docs = [lookup[tag] for tag in original]
        tags = {tag: tags[tag] for tag in original}
    rules = ("\n---\n".join(docs) + "\n").encode()
    if initial and sha256(rules).hexdigest() != INITIAL_RULES:
        raise ValueError("the initial Java rule bundle has changed")
    return tags, rules


def run(path: Path, executable: str, *, initial=False) -> dict:
    tags, rules = _profile(initial)
    cwes = set(tags.values())
    with open_suite(path) as (archive, cases, meta):
        selected = [(case, [f"F{case.number:05d}_{i}.java" for i in range(len(case.files))])
                    for case in cases if case.cwe in cwes]
        if not selected:
            raise ValueError("no Java syntax rules overlap Juliet")
        sources = {name: archive.read(member.path) for case, files in selected
                   for name, member in zip(files, case.files, strict=True)}
    version, roots, hits = _scan(executable, sources, rules, tags)
    ledger = sha256()
    overall, by_cwe = Counter(), defaultdict(Counter)
    for case, files in selected:
        sites = [hits[f] for f in files]
        counts, matches = _grade(case, tuple(roots[f] for f in files), sites, tags)
        overall.update(counts)
        by_cwe[str(case.cwe)].update(counts)
        row = [case.number, case.cwe, sites, matches]
        ledger.update((json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode())
    if overall["cases"] != len(selected) or overall["files"] != len(sources):
        raise ValueError("incomplete syntax trial coverage")
    return {
        "schema": 1, "dataset": meta, "engine": {"sourceFlow": __version__, "astGrep": version},
        "task": "Same-CWE syntax hits in paired Juliet Java 1.3 scenarios only.",
        "javaRules": len(tags), "javaCWEs": sorted(cwes), "overlapCWEs": len(by_cwe),
        "pairedCWEs": sum(c["pairedCases"] > 0 for c in by_cwe.values()),
        "ruleSha256": sha256(rules).hexdigest(), "ledgerSha256": ledger.hexdigest(),
        "overall": _summary(overall), "byCwe": {key: _summary(c) for key, c in by_cwe.items()},
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--juliet", type=Path, default=os.getenv("JULIET_JAVA_ZIP"))
    cli.add_argument("--ast-grep", default=os.getenv("AST_GREP", "ast-grep"))
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--initial", action="store_true", help="Replay the exact initial Java rules")
    args = cli.parse_args(argv)
    if not args.juliet:
        cli.error("provide --juliet or JULIET_JAVA_ZIP for the NIST SARD #111 ZIP")
    try:
        report = run(args.juliet, args.ast_grep, initial=args.initial)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    print(json.dumps({key: report[key] for key in ("overlapCWEs", "pairedCWEs", "overall")},
                     sort_keys=True))


if __name__ == "__main__":
    main()
