"""按现行 CWE 和语法核对已发表的教学证据与未验证项。"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

from evaluation.cwe import example, inventory, taxonomy
from jstring.languages import canonical
from . import catalog, layers, provenance
from .replay import _check, _json

STATUS = dict(pair="语法对照", fact="条件事实", juliet="教学计分", outside="所选练习范围外", open="未验证")
# Reading order only. The assessment is per CWE, never a language applicability claim.
REVIEW = {
    "1 直接核对源码证据": ("syntax", "value", "flow", "control", "types", "lifetime", "concurrency"),
    "2 核对配置或环境": ("config", "runtime"),
    "3 人工核对契约或设计": ("policy", "design"),
    "4 核对硬件资料": ("hardware",),
    "5 先细分或补判断依据": ("decompose", "unknown"),
}
QUEUE = {need: group for group, needs in REVIEW.items() for need in needs}


def _read(name):
    with (example.CATALOG / name).open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def _key(row):
    return int(row["cwe"]), row["language"]


LEVELS = Path(__file__).parent / "results" / "gaps" / "levels.csv"
LEVELS_SHA = "a417dd165ea048d094d3bd7644aa0d22cc9b27b36a1c568ac1dffa53efff5ab0"


def _abstractions(path, detail):
    data = LEVELS.read_bytes()
    _check(sha256(data).hexdigest() == LEVELS_SHA, "different CWE metadata")
    entries = catalog._index(csv.DictReader(StringIO(data.decode("utf-8"))), lambda r: int(r["cwe"]))
    _check(set(entries) == {n for n, r in detail.items() if r["coverage"] != "retired"},
           "catalog IDs or retired entries differ")
    values = {n: (r["abstraction"], r["mappingUsage"]) for n, r in entries.items()}
    if path is not None:
        raw = path.read_bytes()
        _check(sha256(raw).hexdigest() == taxonomy.CATALOG_SHA256, "unexpected CWE ZIP digest")
        with ZipFile(BytesIO(raw)) as z:
            _check(z.namelist() == [taxonomy._MEMBER], "different CWE archive layout")
            root = ElementTree.fromstring(z.read(taxonomy._MEMBER))
        source = taxonomy._entries(root)
        _check(source.keys() == detail.keys() and all(
            (entry.status == "Deprecated") == (detail[n]["coverage"] == "retired")
            for n, entry in source.items()), "catalog IDs or retired entries differ")
        rows = root.findall("Weaknesses/Weakness", taxonomy._NS)
        _check({int(r.attrib["ID"]): (r.attrib["Abstraction"],
                r.findtext("Mapping_Notes/Usage", namespaces=taxonomy._NS))
                for r in rows if r.attrib["Status"] != "Deprecated"} == values, "CWE metadata differs")
    return values


def assemble(catalog_zip=None):
    rows, facts = catalog.assemble()
    totals = catalog.summarize(rows)
    detail = catalog._index(_read("inventory.csv"), lambda r: int(r["cwe"]))
    levels = _abstractions(catalog_zip, detail)
    reasons = catalog._index(_read("outside.csv"), _key)
    origins = catalog._index(provenance.entries(), _key)
    _check(origins.keys() == facts.keys(), "fact origins differ")
    scores = catalog._scores()
    rules = defaultdict(list)
    for rule in _read("rules.csv"):
        rules[_key(rule)].append(rule)
    meta = json.loads((catalog.CURRENT / "coverage.json").read_bytes())
    extras = defaultdict(list)
    for extra in meta.get("classroom", {}).get("supplemental", []):
        _check(_key(extra) in facts, "supplement without a primary fact")
        extras[_key(extra)].append(extra)

    cells = []
    for row in rows:
        n, need = row["cwe"], row["evidence"]
        info = detail[n]
        for lang in catalog.GRAMMARS:
            key, status = (n, lang), row[lang]
            evidence = {}
            if status == "outside":
                evidence = dict(reason=reasons.pop(key)["reason"])
                _check(evidence["reason"].strip(), "missing exclusion reason")
            elif status == "pair":
                evidence = dict(rules=rules.pop(key))
            elif status == "juliet":
                if key in scores:
                    evidence = scores.pop(key)
                else:
                    _check(lang == "java" and info["scoringRules"], "missing Juliet rules")
                    evidence = dict(rules=info["scoringRules"].split("|"),
                                    report="evaluation/cwe/results/catalog/java-coverage.csv")
            elif status == "fact":
                origin = origins.pop(key)
                _check(facts[key].items() <= origin.items(), "changed fact since publication")
                evidence = dict(origin, supplemental=extras.get(key, []))
            cells.append(dict(cwe=n, language=lang, status=status, explicitlyNamed=int(lang in row["named"].split("|")),
                              languageIndependent=row["languageIndependent"], primaryEvidence=need,
                              need=inventory.EVIDENCE[need], abstraction=levels[n][0], mappingUsage=levels[n][1],
                              review=QUEUE[need] if status == "open" else "",
                              definition=row["definition"], evidence=evidence))
    _check(not (reasons or origins or scores or rules), "unused evidence")
    _check(Counter(c["status"] for c in cells) == totals["cells"] and
           Counter(c["status"] for c in cells if c["explicitlyNamed"]) == totals["explicitlyNamed"],
           "cell totals differ")
    layers.attach(cells)
    return cells, totals


def select(cells, number=None, language=None, open_only=False):
    if number is not None and not any(c["cwe"] == number for c in cells):
        raise ValueError(f"CWE-{number} is not a current Weakness")
    return [c for c in cells if (number is None or c["cwe"] == number)
            and (language is None or c["language"] == language)
            and (not open_only or c["status"] == "open")]


def summary(selected, totals):
    pending = [c for c in selected if c["status"] == "open"]
    by_number = {c["cwe"]: c for c in selected}
    return dict(version=totals["version"], statusNames=STATUS,
                selectedNumbers=len(by_number), strongestEvidence=layers.strongest(selected),
                numberAbstraction=Counter(c["abstraction"] for c in by_number.values()),
                numberMappingUsage=Counter(c["mappingUsage"] for c in by_number.values()),
                fullCatalog={k: totals[k] for k in ("current", "anyExercise", "cells", "codes")},
                selected=len(selected), cells=Counter(c["status"] for c in selected),
                explicitlyNamed=Counter(c["status"] for c in selected if c["explicitlyNamed"]),
                languageIndependent=Counter(c["status"] for c in selected if c["languageIndependent"]),
                openByReview=Counter(c["review"] for c in pending),
                openByNeed=Counter(c["primaryEvidence"] for c in pending),
                openByAbstraction=Counter(c["abstraction"] for c in pending))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cwe", nargs="?", help="编号，如 CWE-129")
    cli.add_argument("--language", help="只看一种语法")
    cli.add_argument("--abstraction", choices=("Pillar", "Class", "Base", "Variant", "Compound"))
    cli.add_argument("--mapping", choices=("Allowed", "Allowed-with-Review", "Discouraged", "Prohibited"))
    cli.add_argument("--open-only", action="store_true", help="只看未验证格")
    cli.add_argument("--csv", action="store_true", help="逐格输出 CSV")
    cli.add_argument("--catalog-zip", type=Path, help="用本地冻结版 CWE ZIP 复核编号、抽象层级和映射建议")
    args = cli.parse_args(argv)
    try:
        number = int(args.cwe.upper().removeprefix("CWE-")) if args.cwe else None
        language = canonical(args.language) if args.language is not None else None
        cells, totals = assemble(args.catalog_zip)
        selected = select(cells, number, language, args.open_only)
        if args.abstraction:
            selected = [c for c in selected if c["abstraction"] == args.abstraction]
        if args.mapping:
            selected = [c for c in selected if c["mappingUsage"] == args.mapping]
    except (ValueError, KeyError, OSError) as exc:
        cli.error(str(exc))
    if args.csv:
        writer = csv.DictWriter(sys.stdout, fieldnames=tuple(cells[0]), lineterminator="\n")
        writer.writeheader()
        for cell in selected:
            writer.writerow(dict(cell, evidence=json.dumps(cell["evidence"], ensure_ascii=False, sort_keys=True)))
    else:
        result = summary(selected, totals)
        if number is not None:
            result["details"] = selected
        sys.stdout.write(_json(result).decode())


if __name__ == "__main__":
    main()
