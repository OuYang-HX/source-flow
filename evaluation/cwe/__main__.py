"""Run a paired Juliet experiment without building Java or downloading data."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys

from .experiment import PROFILES, experiment


def _percent(value):
    return f"{100 * value:.2f}%" if value is not None else "n/a"


def summary(report):
    stats, engine, timing = report["dataset"], report["engine"], report["timing"]
    yield f"Juliet Java 1.3 | {engine['astGrep']} | Source Flow {engine['sourceFlow']}"
    yield (f"{stats['selected_files']} files, {stats['selected_methods']} methods "
           f"({stats['positive']} positive, {stats['negative']} negative)")
    yield "Candidates and reviews kept for inspection"
    yield "profile  stage         sites methods  TP  FP  TN  FN  precision   recall      F1"
    for profile in PROFILES:
        result = report["profiles"][profile]
        for stage, metrics in (("ast-grep", result["overall"]["baseline"]),
                               ("+Source Flow", result["overall"]["combined"]),
                               ("point-only", result["pointOnly"]["overall"]["combined"])):
            yield (f"{profile:<8} {stage:<13} {metrics['sites']:>5} {metrics['reviews']:>7} "
                   f"{metrics['tp']:>3} {metrics['fp']:>3} {metrics['tn']:>3} {metrics['fn']:>3} "
                   f"{_percent(metrics['precision']):>10} {_percent(metrics['recall']):>8} "
                   f"{_percent(metrics['f1']):>7}")
    yield "Point-only is the ablation without multi-site deferral."
    for profile in PROFILES:
        result = report["profiles"][profile]
        delta, marks = result["overall"]["delta"], result["manifestOverlap"]
        yield (f"{profile} | {_percent(delta['reviewReduction'])} fewer reviews | "
               f"{_percent(delta['falsePositiveReduction'])} fewer FP | "
               f"{delta['lostPositives']} newly missed | methods hitting an annotated line "
               f"{marks['baselineMethods']} -> {marks['combinedMethods']}")
    yield f"Median milliseconds over {timing['rounds']} runs, including ast-grep startup"
    for files, costs in ((stats["selected_files"], timing["medianMs"]),
                         (timing["small"]["files"], timing["small"]["medianMs"])):
        for profile in PROFILES:
            t = costs[profile]
            yield (f"{files:>3} files | {profile:<7} | ast-grep {t['astGrep']:.2f} | "
                   f"Source Flow {t['sourceFlow']:.2f} | combined {t['combined']:.2f}")


def write_csv(report, output):
    """One stable row per method, without source text or machine-specific timing."""
    writer = csv.writer(output, lineterminator="\n")
    columns = ("sites", "kept", "point_only", "lines", "actions")
    writer.writerow(["key", "positive", "flaw_lines",
                     *(f"{p}_{name}" for p in PROFILES for name in columns)])
    groups = [report["profiles"][p]["methods"] for p in PROFILES]
    for pair in zip(*groups, strict=True):
        first = pair[0]
        row = [first["key"], int(first["label"]), "|".join(map(str, first["flawLines"]))]
        for method in pair:
            if any(first[k] != method[k] for k in ("key", "label", "flawLines")):
                raise ValueError("method labels diverged between rule sets")
            sites = method["sites"]
            row.extend((len(sites), sum(s["action"].startswith("keep:") for s in sites),
                        sum(s["signal"].startswith("keep:") for s in sites),
                        "|".join(str(s["line"]) for s in sites),
                        "|".join(s["action"] for s in sites)))
        writer.writerow(row)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--juliet", type=Path, required=True, help="NIST SARD #111 Java 1.3 ZIP")
    parser.add_argument("--ast-grep", default=os.getenv("AST_GREP", "ast-grep"), help="path to ast-grep")
    parser.add_argument("--rounds", type=int, default=7, help="timed repetitions after one warm-up")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="print JSON with stratified metrics")
    mode.add_argument("--details", action="store_true", help="print JSON including per-method decisions")
    mode.add_argument("--csv", action="store_true", help="print one comparison row per method")
    args = parser.parse_args(argv)
    try:
        report = experiment(args.juliet, args.ast_grep, rounds=args.rounds, details=args.details or args.csv)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    if args.csv:
        write_csv(report, sys.stdout)
    elif args.json or args.details:
        print(json.dumps(report, sort_keys=True, allow_nan=False))
    else:
        print("\n".join(summary(report)))


if __name__ == "__main__":
    main()
