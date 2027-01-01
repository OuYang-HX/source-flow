"""Sparse, additive observations. All previous matrices keep their original definitions."""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from .replay import _check, _json

BASE = Path(__file__).parent
RESULTS = BASE / "results"
# Receipt for the *new* evidence only. Adding observations never clones a matrix.
LAYERS = {"measure": "451072ae897fc4b209e59ed73c4ef893206d3b0feb40410ac2641d62153649a4"}


def measures(folder):
    from . import measure_study as study
    rows = []
    for metric, number in study.METRICS.items():
        info = json.loads((folder / "checks.json").read_bytes())["panels"][metric]
        packet = study.branch_probe.load(folder / (metric + ".json.gz"), info["raw"])
        scores = study.score(metric, packet)
        _check(study.atlas._hash(scores) == info["scores"], "unverified panel")
        _, _, rules = study.panel(metric)
        for lang, splits in sorted(scores["cells"].items()):
            total = sum(splits.values(), Counter())
            ext = study.measure_cases._EXT[lang]
            label = f"observe-{number}-{ext}"
            rows.append(dict(cwe=number, language=lang, previous="pair", fact=study.FACT,
                             contract=dict(metric=metric, maximum=study.measure_cases._MAX[metric]),
                             rule=label, kind=rules[label], selector=metric + ".yml", raw=metric + ".json.gz",
                             inputs=total["inputs"], positive=total["tp"]+total["fn"],
                             negative=total["tn"]+total["fp"], exact=total["exact"], unknown=total["unknown"],
                             wrong=total["wrong"], missed=total["fn"], retained=total["fp"],
                             missing=total["missing"], guards=total["guards"], guardFailures=total["guardFailures"]))
    return _json(rows)


def entries():
    result = defaultdict(list)
    for name, checksum in LAYERS.items():
        directory = RESULTS / name
        raw = (directory / "layer.json").read_bytes()
        _check(sha256(raw).hexdigest() == checksum, "changed supplemental evidence")
        for row in json.loads(raw):
            _check(row["positive"] > 0 and row["negative"] > 0 and row["missing"] == 0
                   and row["guards"] and row["guardFailures"] == 0 and row["wrong"] == 0
                   and row["exact"] + row["unknown"] + row["guards"] == row["inputs"]
                   and row["positive"] + row["negative"] + row["guards"] == row["inputs"],
                   "incomplete supplemental panel")
            paths = {k: (directory / row[k]).relative_to(BASE).as_posix() for k in ("selector", "raw")}
            result[row["cwe"], row["language"]].append(dict(row, **paths, report=name + ".md"))
    return result


def attach(cells):
    added = entries()
    for cell in cells:
        key = cell["cwe"], cell["language"]
        if key not in added:
            continue
        facts = added.pop(key)
        _check(all(fact["previous"] == cell["status"] for fact in facts), "unexpected prior evidence")
        cell["evidence"]["additionalFacts"] = facts
    _check(not added, "unused supplemental facts")


def strongest(selected):
    """Count each selected pair and each identifier once, irrespective of overlapping studies."""
    statuses = defaultdict(set)
    cells = Counter()
    extra = 0
    for c in selected:
        status = c["status"]
        if c["evidence"].get("additionalFacts"):
            extra += 1
            if status in {"pair", "open"}:
                status = "fact"
        cells[status] += 1
        statuses[c["cwe"]].add(status)
    codes = Counter()
    for group in statuses.values():
        key = next((name for value, name in (("juliet", "scored"), ("fact", "fact"), ("pair", "syntax"))
                    if value in group), "open")
        codes[key] += 1
    return dict(codes=codes, cells=cells, supplemented=extra)
