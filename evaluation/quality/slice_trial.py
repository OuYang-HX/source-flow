"""Reuse the original return anchors and ask about each upstream local read."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess

from jstring import Inspector
from . import anchors

_FACT = "initialization"
_INPUT = "7544087cf61f363663ff78096185d26ba1c0c1a357c82cae7f05900ceb649eb3"


def _analyse(raw, name, starts):
    """No labels or test metadata are available to the slice or decision."""
    if not starts:
        return {}, {}, 0
    view = Inspector({name: raw})
    seeds = view.at_many(name, starts, facts="initialization,slice")
    original = {}
    visited = set(starts)
    failed = 0
    for span, record in zip(starts, seeds, strict=True):
        if record.get("byteOffset") != dict(start=span[0], end=span[1]):
            raise ValueError("incorrect seed position")
        original[span] = anchors._decision(_FACT, record["facts"][_FACT])
        graph = record["facts"]["slice"]
        if graph.get("complete") is not True:
            failed += 1
            continue
        for use in graph["uses"]:
            at = use["byteOffset"]
            visited.add((at["start"], at["end"]))
    expanded = dict(original)
    extra = sorted(visited.difference(starts))
    if extra:
        results = view.at_many(name, extra, facts=_FACT)
        for span, answer in zip(extra, results, strict=True):
            if answer.get("byteOffset") != dict(start=span[0], end=span[1]):
                raise ValueError("incorrect expanded read position")
            expanded[span] = anchors._decision(_FACT, answer["facts"][_FACT])
    return original, expanded, failed


def run(executable, baseline):
    expected = baseline["results"][_FACT]
    cohort = list(anchors._population(_FACT))
    if anchors._digest(cohort) != _INPUT or expected["inputSha256"] != _INPUT:
        raise ValueError("initialization population changed")
    sources = {f"X{i:05d}.{ext}": text.encode() for i, (ext, text, *_) in enumerate(cohort)}
    _, pack = anchors._pack(_FACT, {ext for ext, *_ in cohort})
    if sha256(pack).hexdigest() != expected["packSha256"]:
        raise ValueError("initialization selectors changed")
    exe = shutil.which(executable)
    if not exe or subprocess.check_output([exe, "--version"], timeout=15, text=True).strip() != baseline["astGrep"]:
        raise ValueError("scanner version mismatch")
    hits = anchors._hits(_FACT, sources, anchors._scan(str(Path(exe).resolve()), sources, pack))
    if anchors._digest(hits) != expected["captureSha256"]:
        raise ValueError("initialization candidate mismatch")
    results = {k: _analyse(src, k, hits[k]) for k, src in sources.items()}
    original, enhanced, delta = [], [], Counter(recoveredPositive=0, newNegativeReview=0)
    for (ext, text, lo, hi, label), file in zip(cohort, sources, strict=True):
        previous, expanded, failed = results[file]
        for output, predictions in ((original, previous), (enhanced, expanded)):
            hit = (lo, hi) in predictions
            output.append((ext, anchors._digest([ext, text, lo, hi]), label,
                           predictions.get((lo, hi), "miss"), len(predictions) - int(hit)))
        if not all(expanded[site] == action for site, action in previous.items()):
            raise ValueError("a seed decision was changed")
        additions = set(expanded) - set(previous)
        delta.update(newLocations=len(additions), incompleteSlices=failed,
                     newUnknown=sum(expanded[pos] == "unknown" for pos in additions),
                     newReviews=sum(expanded[pos] != "remove" for pos in additions))
        if label is not None and (lo, hi) in additions and expanded[lo, hi] != "remove":
            delta["recoveredPositive" if label else "newNegativeReview"] += 1
    direct = anchors._aggregate(original)
    if any(expected[name] != value for name, value in direct.items()):
        raise ValueError("original decisions changed")
    # A location reached by following data edges is not a syntax hit.
    result = anchors._aggregate(enhanced)
    for group in ("allRows", "unique"):
        for row in result[group].values():
            for key in list(row):
                if key.startswith("syntax"):
                    row["expanded" + key[6:]] = row.pop(key)
    return dict(schema=1, inputSha256=_INPUT, packSha256=expected["packSha256"],
                captureSha256=expected["captureSha256"], direct=direct, slice=result, delta=dict(delta))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("anchors", type=Path)
    args = cli.parse_args()
    try:
        report = run(os.environ.get("AST_GREP", "ast-grep"), json.loads(args.anchors.read_bytes()))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    print(json.dumps(report, sort_keys=True, indent=2))
    return int(any(r.get("addedMiss", 0) or r.get("boundaryRemoved", 0)
                   for r in report["slice"]["allRows"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
