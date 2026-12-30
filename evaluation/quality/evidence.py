"""Project narrow, non-exclusive language facts onto the frozen CWE catalog.

This does not score vulnerabilities. A row records exactly one measured
contract with witnesses for both outcomes. Parent IDs are never filled in by
inheritance and a single underlying query can contribute to multiple views.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from collections.abc import Iterable

from . import anchors, numeric_conversions as numbers

ROOT = Path(__file__).resolve().parent
MATRIX = ROOT.parent / "cwe/results/catalog/matrix.csv"
LANG = {"cpp": "cpp", "c": "c", "py": "python", "rs": "rust", "java": "java", "js": "javascript", "go": "go"}
LANGUAGES = frozenset((*LANG.values(), "typescript", "tsx", "arkts", "sql"))


def _file(folder, summary, name):
    data = (folder / name).read_bytes()
    if sha256(data).hexdigest() != summary["evidence"][name]:
        raise ValueError(f"evidence file changed: {name}")
    return data


def _ledger(folder, summary, initial, fact):
    expected = initial["results"][fact]
    data = [json.loads(line) for line in _file(folder, summary, fact + ".jsonl").splitlines()]
    cohort = list(anchors._population(fact))
    if anchors._digest(cohort) != anchors.INPUTS[fact] or expected["inputSha256"] != anchors.INPUTS[fact]:
        raise ValueError("population changed")
    rules, pack = anchors._pack(fact, {r[0] for r in cohort})
    if (_file(folder, summary, fact + ".yml") != rules or sha256(pack).hexdigest() != expected["packSha256"]
            or sha256(rules).hexdigest() != expected["ruleSha256"]):
        raise ValueError("selector changed")
    for (ext, text, start, end, label), row in zip(cohort, data, strict=True):
        if row[:2] != [ext, anchors._digest([ext, text, start, end])] or row[2] is not label:
            raise ValueError("ledger key or label changed")
    if any(expected[key] != v for key, v in anchors._aggregate(data).items()):
        raise ValueError("inconsistent decisions")
    return data


def _boundary(rows: Iterable):
    """Only subtract unknown controls, never assume all unlabelled hits are unknown."""
    seen, counts = set(), Counter()
    for ext, key, label, action, _ in rows:
        if key not in seen and label is None and action == "unknown":
            counts[ext] += 1
        seen.add(key)
    return counts


def _directions():
    """An explicit view of the pre-existing grid, without extra samples."""
    by_key = {}
    for lang, types in numbers._TYPES.items():
        for src, dst in product(types, repeat=2):
            if (types[src] < 0) == (types[dst] < 0):
                continue
            code = 195 if types[src] < 0 else 196
            # Both signs include zero. For the other operand take the
            # negative source minimum or unsigned maximum, respectively.
            low, high = numbers._limits(types[src])
            for value in (0, low if code == 195 else high):
                file, text, expr = numbers._source(lang, src, dst, "copy", value)
                start = text.encode().rindex(expr.encode())
                key = anchors._digest([file.split(".")[-1], text, start, start + len(expr.encode())])
                if key in by_key:
                    raise ValueError("duplicate sign cohort member")
                by_key[key] = (code, lang)
    return by_key


def project(folder):
    summary = json.loads((folder / "summary.json").read_bytes())
    generated, rows = summary["generated"], []

    def pair(cwe, lang, name, pos, neg, missed, extra, unknown=0):
        if any(type(n) is not int or n < 0 for n in (pos, neg, missed, extra, unknown)):
            raise ValueError("invalid observation count")
        if missed > pos or extra > neg or not pos or not neg or unknown > pos + neg:
            raise ValueError("insufficient two-sided evidence")
        rows.append(dict(cwe=cwe, language=lang, contract=name, positive=pos, negative=neg,
                         positiveMissed=missed, negativeRetained=extra, unknown=unknown))

    # A complete no-extra direct-call graph, with one module per file.
    for lang, data in generated["dependencies"].items():
        counts = data["counts"]
        if (counts["graphs"] != counts["exactGraphs"] or data["resolved"]["missing"]
                or data["resolved"]["extra"]):
            raise ValueError("partial direct-call exercise")
        pair(1047, lang, "multi-module-cycle", counts["positive"], counts["negative"],
             counts["positive"] - counts["positive_correct"],
             counts["negative"] - counts["negative_correct"])
        layers = data["contracts"]["horizontal"]
        if layers.get("mismatch") or sum(layers.values()) != counts["edges"]:
            raise ValueError("layer contract mismatches")
        pair(1054, lang, "horizontal-layer-skip", layers["skips"], counts["edges"] - layers["skips"], 0, 0)

    # The same scalar exercises describe the absent definition and its use.
    # Count no declaration claim for Python or hoisted ECMAScript bindings.
    expanded = json.loads(_file(folder, summary, "expanded.json"))
    anchor = json.loads(_file(folder, summary, "anchors.json"))
    direct = anchor["results"]["initialization"]
    if (expanded["inputSha256"] != anchors.INPUTS["initialization"]
            or any(expanded[k] != direct[k] for k in ("packSha256", "captureSha256"))
            or any(expanded["direct"][k] != direct[k] for k in ("allRows", "unique", "decisionSha256"))
            or generated["initialization"]["differences"]):
        raise ValueError("unexpected initialization cohort")
    boundary = _boundary(_ledger(folder, summary, anchor, "initialization"))
    for ext, count in expanded["slice"]["unique"].items():
        # slice_trial preserves every seed verdict. A newly reached ungraded
        # position would require its own ledger before making this projection.
        if count.get("boundaryHit", 0) != direct["unique"][ext].get("boundaryHit", 0):
            raise ValueError("expanded controls need individual decisions")
        if not (count.get("positive") and count.get("negative")):
            continue  # Implicit initial values alone cannot witness a positive.
        args = [count["positive"], count["negative"], count["positive"] - count["positiveReview"],
                count["negativeReview"], count["unknown"] - boundary[ext]]
        if ext in {"c", "cpp", "java", "rs"}:
            pair(456, LANG[ext], "automatic-scalar-initialization", *args)
        pair(457, LANG[ext], "local-read-before-initialization", *args)

    # Sign subgroups and the numeric preservation contract share inputs.
    cohort = anchor["results"]["conversions"]
    ledger = _ledger(folder, summary, anchor, "conversions")
    boundary = _boundary(ledger)
    for ext, count in cohort["unique"].items():
        if count.get("positive") and count.get("negative"):
            pair(681, LANG[ext], "integer-value-change", count["positive"], count["negative"],
                 count["positive"] - count["positiveReview"], count["negativeReview"],
                 count["unknown"] - boundary[ext])
    directions = _directions()
    by_sign = {}
    for ext, key, label, action, _ in ledger:
        if key in directions:
            code, lang = directions.pop(key)
            if label is None or LANG[ext] != lang:
                raise ValueError("sign view has no oracle")
            by_sign.setdefault((code, lang), Counter()).update(anchors._score(label, action))
    if directions:
        raise ValueError("missing sign subgroup")
    for (code, lang), count in by_sign.items():
        name = "signed-to-unsigned" if code == 195 else "unsigned-to-signed"
        pair(code, lang, name, count["positive"], count["negative"],
             count["positive"] - count["positiveReview"], count["negativeReview"], count["unknown"])
    return sorted(rows, key=lambda row: (row["cwe"], row["language"]))


def coverage(rows, public_scores=()):
    with MATRIX.open(encoding="utf-8", newline="") as source:
        catalog = {int(r["cwe"]): r for r in csv.DictReader(source) if r["coverage"] != "retired"}
    known = {k for k, row in catalog.items() if row["coverage"] in {"syntax", "scored"}}
    measured = {r["cwe"] for r in rows}
    cells = {(r["cwe"], r["language"]) for r in rows}
    if (len(catalog) != 957 or len(known) != 85 or not measured <= catalog.keys()
            or len(cells) != len(rows) or not all(lang in LANGUAGES and lang in catalog[k] for k, lang in cells)):
        raise ValueError("inconsistent catalog evidence")
    scored = {r["cwe"] for r in public_scores}
    extra = {(r["cwe"], r["language"]) for r in public_scores}
    if (len(extra) != len(public_scores) or cells & extra
            or not all(code in catalog and lang in LANGUAGES and catalog[code][lang] == "open"
                       for code, lang in extra)):
        raise ValueError("invalid supplemental score")
    observed = known | measured | scored
    counts = dict(current=len(catalog), originalExercises=len(known), factOnly=sorted(measured - known - scored),
                  factCells=len(cells), anyExercise=len(observed), open=len(catalog.keys() - observed))
    if extra:
        counts["additionalScoredCells"] = len(extra)
    return counts


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("proof", type=Path, help="complete output of evaluation.quality.replay")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    rows = project(args.proof)
    counts = coverage(rows)
    with args.out.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=tuple(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
