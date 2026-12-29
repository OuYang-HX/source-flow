"""Compare literal and complete boolean facts on SARD #111 Java 570/571 pairs.

Each positive has one if. A control may include cleanup guards, so count a
constant in any of its guards once per scenario, irrespective of polarity.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from tree_sitter import Query, QueryCursor

from jstring import Inspector, __version__
from jstring.languages import grammar
from jstring.structure import enclosing

from .branch_trial import _decide
from .scenarios import scenario_groups
from .suite import open_suite
from .syntax_trial import _scan, _summary

EXPECTED = {570: "false", 571: "true"}
RULES = b"""id: if-condition
language: Java
severity: info
message: Java if condition
rule:
  kind: parenthesized_expression
  inside: {kind: if_statement, field: condition}
"""
_CONDITIONS = Query(grammar("java"), "(if_statement condition: (_) @condition)")


def _predict(raw, root, hits):
    """Check the full inventory before stripping the required Java parentheses."""
    wrappers = {n.byte_range: n for n in QueryCursor(_CONDITIONS).captures(root).get("condition", [])}
    if sorted(hits) != [(lo, hi, "if-condition") for lo, hi in sorted(wrappers)]:
        raise ValueError("ast-grep and Java if conditions disagree")
    spans = []
    for lo, hi, _ in hits:
        test, = [n for n in wrappers[lo, hi].named_children if not n.is_extra]
        spans.append(test.byte_range)
    answers = Inspector({"F.java": raw}).at_many("F.java", spans, facts="state,value")
    rows = []
    for (lo, hi), answer in zip(spans, answers, strict=True):
        if answer.get("byteOffset") != dict(start=lo, end=hi):
            raise ValueError("unmatched condition offset")
        literal = {b"true": "true", b"false": "false"}.get(raw[lo:hi], "unknown")
        rows.append(dict(start=lo, end=hi, **_decide(literal, answer["facts"])))
    return rows


def _pair(case, root, rows):
    """Join template labels after prediction. No inference from comment or flaw lines."""
    groups = scenario_groups(case, (root,))
    if "bad" not in groups or len(groups) != 2:
        raise ValueError("expected one paired positive and control")
    owners = {start: key for key, positions in groups.items() for _, start in positions}
    bad, good = [], []
    for row in rows:
        test = root.descendant_for_byte_range(row["start"], row["end"])
        owner = owners.get(enclosing(test).start_byte)
        if owner is None:
            raise ValueError("condition outside paired scenarios")
        (bad if owner == "bad" else good).append(row)
    if len(bad) != 1 or not good:
        raise ValueError("expected one positive condition and at least one control condition")
    return dict(case=case.number, cwe=case.cwe, expected=EXPECTED[case.cwe], bad=bad[0], good=good)


def _score(pairs):
    result = dict(pairedCases=len(pairs), sites=sum(1 + len(p["good"]) for p in pairs))
    correct = {}
    for name in ("syntax", "combined"):
        correct[name] = {p["case"] for p in pairs if p["bad"][name] == p["expected"]}
        unknown = sum(p["bad"][name] == "unknown" for p in pairs)
        controls = [sum(r[name] != "unknown" for r in p["good"]) for p in pairs]
        result[name] = _summary(dict(
            bad=len(pairs), badHit=len(correct[name]), badUnknown=unknown,
            badWrong=len(pairs) - len(correct[name]) - unknown,
            good=len(pairs), goodHit=sum(n > 0 for n in controls), goodHitSites=sum(controls),
        ))
    result["delta"] = dict(added=len(correct["combined"] - correct["syntax"]),
                           lost=len(correct["syntax"] - correct["combined"]),
                           goodHitChange=result["combined"]["goodHit"] - result["syntax"]["goodHit"])
    return result


def run(path: Path, executable: str):
    with open_suite(path) as (archive, cases, meta):
        selected = {f"F{i}.java": c for i, c in enumerate(cases) if c.cwe in EXPECTED}
        if {c.cwe for c in selected.values()} != EXPECTED.keys() or any(
                len(c.files) != 1 for c in selected.values()):
            raise ValueError("expected single-file cases for both CWE-570 and CWE-571")
        sources = {name: archive.read(c.files[0].path) for name, c in selected.items()}
    version, roots, hits = _scan(executable, sources, RULES, {"if-condition"})
    rows = {f: _predict(raw, roots[f], hits[f]) for f, raw in sources.items()}
    pairs = [_pair(c, roots[f], rows[f]) for f, c in selected.items()]
    return {
        "schema": 1, "dataset": meta,
        "task": "Literal vs added complete boolean facts on paired Juliet Java 1.3 if conditions.",
        "labels": "Template labels only. Case 21015 retains the true label even though nextInt() "
                  "can equal Integer.MAX_VALUE.",
        "engine": {"sourceFlow": __version__, "astGrep": version, "facts": "state,value"},
        "ruleSha256": sha256(RULES).hexdigest(),
        "ledgerSha256": sha256(json.dumps(pairs, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "overall": _score(pairs),
        "byCwe": {str(cwe): _score([p for p in pairs if p["cwe"] == cwe]) for cwe in EXPECTED},
        "decisions": pairs,
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    if not (path := os.getenv("JULIET_JAVA_ZIP")):
        cli.error("set JULIET_JAVA_ZIP to the NIST SARD #111 ZIP")
    try:
        report = run(Path(path), os.getenv("AST_GREP", "ast-grep"))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    print(json.dumps(report["overall"], sort_keys=True))


if __name__ == "__main__":
    main()
