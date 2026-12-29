"""Compare direct decimal conditions with complete facts on SARD #112 C 570/571 pairs.

Each file goes to ast-grep on stdin and to its own in-memory Inspector. No
preprocessing, headers, builds or sample execution. Join labels after prediction.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess

from tree_sitter import Query, QueryCursor

from jstring import Inspector, __version__
from jstring.languages import grammar
from jstring.structure import enclosing, function_name

from .boolean_trial import EXPECTED, _score
from .branch_trial import _conditions, _decide, _scan
from .native_suite import SHA256, read

RULES = b"ast-grep run --stdin --lang c --json=stream --kind if_statement\ncondition: [0-9]+ (zero/nonzero)\n"
_CONDITIONS = Query(grammar("c"), "(if_statement condition: (_) @condition)")


def _truth(fact):
    """Convert only a single complete integer. _decide checks booleans strictly."""
    if fact.get("complete") is True and fact.get("kind") == "integer" and type(fact.get("value")) is int:
        return dict(kind="boolean", complete=True, value=fact["value"] != 0)
    return fact


def _predict(raw, stream):
    inspector = Inspector({"Trial": raw}, languages={"Trial": "c"})
    spans = _conditions(inspector, "c", raw, stream)
    root = inspector.evaluator.root_of("Trial")
    wrappers = QueryCursor(_CONDITIONS).captures(root).get("condition", [])
    if not spans or spans != sorted(n.named_child(0).byte_range for n in wrappers):
        raise ValueError("ast-grep and C if conditions disagree")
    answers = inspector.at_many("Trial", spans, facts="state,value")
    rows = []
    for (lo, hi), answer in zip(spans, answers, strict=True):
        if answer.get("byteOffset") != dict(start=lo, end=hi):
            raise ValueError("unmatched condition offset")
        token = raw[lo:hi]
        literal = "unknown"
        if token.isdigit():
            literal = "true" if token.strip(b"0") else "false"
        facts = answer["facts"]
        decision = _decide(literal, {key: _truth(facts[key]) for key in ("state", "value")})
        rows.append(dict(start=lo, end=hi, stateComplete=facts["state"].get("complete") is True,
                         valueComplete=facts["value"].get("complete") is True, **decision))
    return root, rows


def _pair(case, root, rows):
    """The annotated if must be in the bad entry. Count every guard in good1."""
    member, = case.files
    line, = member.lines
    entry = Path(member.path).stem + "_bad"
    bad, good = [], []
    for row in rows:
        test = root.descendant_for_byte_range(row["start"], row["end"])
        owner = function_name(enclosing(test), "c")
        site = dict(row, line=test.parent.parent.start_point.row + 1)
        if owner == entry and site["line"] == line:
            bad.append(site)
        elif owner == "good1":
            good.append(site)
        else:
            raise ValueError("condition outside good1 or the manifest's annotated bad if")
    if len(bad) != 1 or not good:
        raise ValueError("expected one positive and at least one control condition")
    return dict(case=case.number, cwe=case.cwe, expected=EXPECTED[case.cwe], manifestLine=line,
                sourceSha256=sha256(root.text).hexdigest(), bad=bad[0], good=good)


def run(path: Path, executable: str):
    cases, sources, meta = read(path, "c")
    found = shutil.which(executable)
    if not found:
        raise ValueError("ast-grep executable not found")
    exe = str(Path(found).resolve())
    version = subprocess.run([exe, "--version"], capture_output=True, check=True,
                             text=True, timeout=15).stdout.strip()
    if version != "ast-grep 0.51.4":
        raise ValueError("use ast-grep 0.51.4 for the C boolean trial")
    predictions = [_predict(raw, _scan(exe, "c", raw)) for raw in sources]
    pairs = [_pair(case, root, rows) for case, (root, rows) in zip(cases, predictions, strict=True)]
    return {
        "schema": 1, "dataset": meta,
        "task": "Direct digit literals vs added complete boolean or integer facts on Juliet C if conditions.",
        "labels": "Manifest flaw line and direction for the positive. Any constant guard in good1 "
                  "counts once per control. Template labels only, with no headers loaded.",
        "engine": {"sourceFlow": __version__, "astGrep": version, "facts": "state,value"},
        "rule": RULES.decode(), "ruleSha256": sha256(RULES).hexdigest(),
        "ledgerSha256": sha256(json.dumps(pairs, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "overall": _score(pairs),
        "byCwe": {str(cwe): _score([p for p in pairs if p["cwe"] == cwe]) for cwe in EXPECTED},
        "decisions": pairs,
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
