"""Recount both SARD #111 runs and compare the engine with the protocol fixed."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess

from .compare import _check, compare
from .measure import MODELED, PROFILES
from .replay import engine_digest, protocol


def _trace(control, treatment, first, second):
    frozen = protocol()
    engine = engine_digest()
    for trace, wanted, run in ((control, False, first), (treatment, True, second)):
        _check(trace["schema"] == 1 and trace["primitiveFields"] is wanted, "unexpected control arm")
        _check(trace["protocolSha256"] == frozen, "protocol drift")
        _check(trace["engineSha256"] == engine, "engine sources changed")
        _check(trace["ledgerSha256"] == run["ledgerSha256"], "trace does not match ledger")
        _check(trace["files"] == run["dataset"]["java_files"] and trace["captures"] > 0,
               "incomplete capture trace")
        digest = trace["inputSha256"]
        _check(isinstance(digest, str) and len(digest) == 64 and len(bytes.fromhex(digest)) == 32,
               "invalid capture digest")
    keys = ("files", "captures", "inputSha256", "protocolSha256", "engineSha256")
    _check(all(control[k] == treatment[k] for k in keys), "scanner input or capture positions changed")
    return {k: control[k] for k in keys}


def _same_inputs(before, after):
    for key in ("dataset", "modeled", "ruleSha256"):
        _check(before[key] == after[key], f"{key} changed")
    for key in ("astGrep", "treeSitter", "java", "sourceFlow"):
        _check(before["engine"][key] == after["engine"][key], f"{key} changed")
    _check(before["engine"]["python"].rsplit(".", 1)[0] == after["engine"]["python"].rsplit(".", 1)[0],
           "Python major or minor version changed")
    for profile in PROFILES:
        for n in map(str, sorted(MODELED)):
            a = before["profiles"][profile]["byCwe"][n]
            b = after["profiles"][profile]["byCwe"][n]
            _check(a["baseline"] == b["baseline"], f"baseline changed for {profile} CWE-{n}")


def _changes(previous, current):
    """Every originally selected scenario must still have the same label and site count."""
    changes = {key: {n: Counter(removed=0, added=0) for n in sorted(MODELED)} for key in PROFILES}
    for a, b in zip(previous, current, strict=True):
        for key in ("number", "cwe", "family", "variant"):
            _check(a[key] == b[key], f"{key} differs at case {a['number']}")
        for key in ("files", "arguments", "annotatedLines", "scenariosNegative", "scenariosPositive"):
            _check(a["counts"].get(key) == b["counts"].get(key), f"input count changed at {a['number']}")
        for profile in PROFILES:
            for suffix in ("Sites", "Overlap"):
                key = profile + suffix
                _check(a["counts"].get(key) == b["counts"].get(key), f"site count changed at {a['number']}")
        _check(a["profiles"].keys() == b["profiles"].keys(), "profile set changed")
        for key in a["profiles"]:
            left = a["profiles"][key]["scenarios"]
            right = b["profiles"][key]["scenarios"]
            _check(left.keys() == right.keys(), f"scenario labels changed at {a['number']}")
            for label, (sites, kept, _) in left.items():
                _check(sites == right[label][0], f"syntax matches changed at {a['number']}")
                here = bool(right[label][1])
                if label == "bad":
                    _check(not kept or here, f"positive lost at {a['number']}")
                elif here != bool(kept):
                    changes[key][a["cwe"]]["added" if here else "removed"] += 1
    return changes


def run(old: Path, new: Path):
    # Independently validate each full ledger, its digest, line coverage and PR control.
    first, second = compare(old), compare(new)
    _check(first["prLedgerSha256"] == second["prLedgerSha256"], "PR control changed")
    before, after = [json.loads((path / "report.json").read_bytes()) for path in (old, new)]
    _same_inputs(before, after)
    expect = json.loads((Path(__file__).parent / "results" / "summary.json").read_bytes())
    _check(before["ledgerSha256"] == expect["ledgerSha256"], "control differs from historical ledger")
    left_trace, right_trace = [json.loads((path / "trace.json").read_bytes()) for path in (old, new)]
    trace = _trace(left_trace, right_trace, before, after)
    with (old / "cases.jsonl").open("rb") as a, (new / "cases.jsonl").open("rb") as b:
        changes = _changes(map(json.loads, a), map(json.loads, b))
    profiles = {}
    for profile in PROFILES:
        table = {}
        left = before["profiles"][profile]
        right = after["profiles"][profile]
        for n, counts in changes[profile].items():
            original = left["byCwe"][str(n)]["combined"]
            latest = right["byCwe"][str(n)]["combined"]
            _check(original["fp"] - counts["removed"] + counts["added"] == latest["fp"],
                   f"unexplained negative transitions for CWE-{n}")
            table[str(n)] = dict(baseline=right["byCwe"][str(n)]["baseline"], before=original,
                                 after=latest, negativeTransitions=dict(counts))
        added = sum(row["added"] for row in changes[profile].values())
        removed = sum(row["removed"] for row in changes[profile].values())
        start, end = left["overall"]["combined"], right["overall"]["combined"]
        effect = dict(reviewsBefore=start["reviews"], reviewsAfter=end["reviews"],
                      negativesAdded=added, negativesRemoved=removed, netRemoved=removed - added,
                      lostPositives=start["tp"] - end["tp"])
        profiles[profile] = {"byCwe": table, "before": left["overall"], "after": right["overall"],
                             "fieldEffect": effect, "pointOnly": right["pointOnly"]}
    return {"schema": 1, "dataset": after["dataset"], "ruleSha256": after["ruleSha256"], "trace": trace,
            "previousLedger": first["ledgerSha256"], "currentLedger": second["ledgerSha256"],
            "prLedger": second["prLedgerSha256"], "coverage": after["coverage"]["total"],
            "profiles": profiles}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before", type=Path)
    cli.add_argument("after", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--juliet", type=Path, help="replay changed cases for a diagnostic breakdown")
    cli.add_argument("--ast-grep", default=os.environ.get("AST_GREP", "ast-grep"))
    args = cli.parse_args(argv)
    try:
        report = run(args.before, args.after)
        if args.juliet:
            from .transitions import audit
            report["guardedAudit"] = audit(args.before, args.after, args.juliet, args.ast_grep)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes((json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    guarded = report["profiles"]["guarded"]
    print(json.dumps({"fieldEffect": guarded["fieldEffect"],
                      "vsSyntax": guarded["after"]["delta"]}, sort_keys=True))


if __name__ == "__main__":
    main()
