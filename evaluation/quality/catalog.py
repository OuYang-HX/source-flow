"""Offline index of published exercises. Never infer coverage from taxonomy ancestry."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import sys

from evaluation.cwe import example, inventory, matrix
from jstring.languages import canonical
from . import evidence
from .replay import _check, _json

# fact_history.py's 0.59 receipt pins its source and imports ROOT as its
# default stopping point. New lookups follow CURRENT, including later tables.
ROOT = evidence.ROOT / "results" / "gouache"
CURRENT = evidence.ROOT / "results" / "easel"
GRAMMARS = tuple(matrix.GRAMMARS)
OBSERVED = frozenset({"pair", "juliet", "fact"})


def _records(path, text):
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            yield {k: v if k in text else int(v) for k, v in row.items()}


def _index(rows, key):
    data = {}
    for row in rows:
        item = key(row)
        _check(item not in data, "duplicate evidence key")
        data[item] = row
    return data


def _scores(folder=CURRENT):
    """Additional method-level scores live beside, and never rewrite, the original matrix."""
    metadata = json.loads((folder / "coverage.json").read_bytes())
    entries = metadata.get("publicScores", [])
    _check(len(entries) == metadata["coverage"].get("additionalScoredCells", 0), "missing score")
    if entries:
        from .assertion_study import public_entry
        supported = [public_entry()]
        _check(all(_json(row) in [_json(item) for item in supported] for row in entries),
               "unregistered teaching score")
    return _index(entries, lambda r: (r["cwe"], r["language"]))


def _published(folder=CURRENT):
    rows = list(_records(folder / "facts.csv", {"language", "contract"}))
    metadata = json.loads((folder / "coverage.json").read_bytes())
    _check(evidence.coverage(rows, metadata.get("publicScores", [])) == metadata["coverage"],
           "inconsistent published evidence")
    for item in rows:
        _check(item["contract"] and min(item["positive"], item["negative"]) > 0 and
               0 <= item["positiveMissed"] <= item["positive"] and
               0 <= item["negativeRetained"] <= item["negative"] and
               0 <= item["unknown"] <= item["positive"] + item["negative"], "invalid evidence")
    return _index(rows, lambda r: (r["cwe"], r["language"]))


def assemble(folder=CURRENT):
    facts = _published(folder)
    scores = _scores(folder)
    with (example.CATALOG / "inventory.csv").open(encoding="utf-8", newline="") as source:
        detail = _index(csv.DictReader(source), lambda r: int(r["cwe"]))
    with evidence.MATRIX.open(encoding="utf-8", newline="") as source:
        original = _index(csv.DictReader(source), lambda r: int(r["cwe"]))
    _check(detail.keys() == original.keys() and len(detail) == 985, "inconsistent source catalogs")
    rows = []
    for code, record in sorted(original.items()):
        info = detail[code]
        _check(all(info[k] == record[k] for k in ("coverage", "primaryEvidence", "languageIndependent")),
               "catalog metadata disagreement")
        if record["coverage"] == "retired":
            continue
        cells = {}
        for lang in GRAMMARS:
            status = record[lang]
            if (code, lang) in facts:
                _check(status == "open", "a measured cell cannot overwrite an earlier exercise")
                status = "fact"
            if (code, lang) in scores:
                _check(status == "open", "scoring cannot overwrite an earlier exercise")
                status = "juliet"
            _check(status in OBSERVED | {"open", "outside"}, "unknown coverage class")
            cells[lang] = status
        active = set(cells.values()).intersection(OBSERVED)
        if not active:
            kind = "open"
        elif "juliet" in active:
            kind = "scored"
        else:
            kind = "syntax" if "pair" in active else "fact"
        rows.append(dict(cwe=code, evidence=record["primaryEvidence"], coverage=kind,
                         languageIndependent=int(record["languageIndependent"]),
                         named=info["projectLanguagesNamed"], **cells, definition=info["definition"]))
    _check(len(rows) == 957 and sum(r["languageIndependent"] for r in rows) == 770, "catalog size changed")
    return rows, facts


def summarize(rows):
    by_lang = {lang: Counter() for lang in GRAMMARS}
    by_need, by_named = defaultdict(Counter), Counter()
    codes, cells = Counter(), Counter()
    for row in rows:
        codes[row["coverage"]] += 1
        by_need[row["evidence"]][row["coverage"]] += 1
        named = set(row["named"].split("|")) - {""}
        _check(named <= by_lang.keys(), "unsupported named language")
        for lang in GRAMMARS:
            key = row[lang]
            by_lang[lang][key] += 1
            cells[key] += 1
            if lang in named:
                by_named[key] += 1
    return dict(version="5.1", codes=codes, cells=cells, perGrammar=by_lang, priorEvidence=by_need,
                explicitlyNamed=by_named, current=len(rows), anyExercise=len(rows) - codes["open"])


def export(rows):
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=tuple(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode()


def lookup(number, language, folder=CURRENT):
    lang = canonical(language)
    rows, facts = assemble(folder)
    result = example.lookup(number, lang)
    row = next((r for r in rows if r["cwe"] == number), None)
    result["exerciseStatus"] = row[lang] if row else "retired"
    result["sourceFacts"] = facts.get((number, lang))
    if result["sourceFacts"]:
        result["scope"] = "teaching contract only"
    score = _scores(folder).get((number, lang))
    if score:
        result["publicScore"] = score
        result["scope"] = "separate teaching method score under explicit assumptions"
    if score or (result["sourceFacts"] or {}).get("contract") == "assertion-enabled-boolean-domain":
        from .assertion_study import rule_docs
        result["pack"], result["rules"] = rule_docs(lang)
    if number in {130, 463, 464} and result["sourceFacts"]:
        from . import palette_study
        _, contract, languages = palette_study.BOARDS[number]
        if lang in languages and result["sourceFacts"]["contract"] == contract:
            path, rules = palette_study.rules(palette_study.ROOT, lang)
            pack = palette_study.ROOT.relative_to(evidence.ROOT.parents[1]).as_posix() + "/" + path
            result.update(pack=pack, rules=rules)
    if number == 908 and (result["sourceFacts"] or {}).get("contract") == "explicit-ticket-use-before-initialization":
        from . import badge_study
        path, rules = badge_study.rules(badge_study.ROOT, lang)
        pack = badge_study.ROOT.relative_to(evidence.ROOT.parents[1]).as_posix() + "/" + path
        result.update(pack=pack, rules=rules)
    if number == 372 and (result["sourceFacts"] or {}).get("contract") == "event-membership-equals-condition":
        from . import gouache_study
        path, rules = gouache_study.rules(gouache_study.ROOT, lang)
        pack = gouache_study.ROOT.relative_to(evidence.ROOT.parents[1]).as_posix() + "/" + path
        result.update(pack=pack, rules=rules)
    if number == 1091 and (result["sourceFacts"] or {}).get("contract") == "explicit-last-use-finalization":
        from . import pastel_study
        path, rules = pastel_study.rules(pastel_study.ROOT, lang)
        pack = pastel_study.ROOT.relative_to(evidence.ROOT.parents[1]).as_posix() + "/" + path
        result.update(pack=pack, rules=rules)
    if number == 1051 and (result["sourceFacts"] or {}).get("contract") == "declared-drawing-node-name":
        from . import ochre_study
        path, rules = ochre_study.rules(ochre_study.ROOT, lang)
        pack = ochre_study.ROOT.relative_to(evidence.ROOT.parents[1]).as_posix() + "/" + path
        result.update(pack=pack, rules=rules)
    if (result["sourceFacts"] or {}).get("contract") in {
            "assumed-leading-key-search", "explicit-finalization-go-integers",
            "declared-direct-call-relationships"}:
        from . import atlas, atlas_catalog
        path, rules = atlas_catalog.rules(atlas.ROOT, number, lang)
        pack = atlas.ROOT.relative_to(evidence.ROOT.parents[1]).as_posix() + "/" + path
        result.update(pack=pack, rules=rules)
    if number in {1101, 1103} and result["sourceFacts"]:
        from . import easel_catalog, easel_study
        if (number, result["sourceFacts"]["contract"]) in easel_study.probe.MODELS.values():
            path, rules = easel_catalog.rules(easel_study.ROOT, number, lang)
            pack = easel_study.ROOT.relative_to(evidence.ROOT.parents[1]).as_posix() + "/" + path
            result.update(pack=pack, rules=rules)
    if number in {1103, 1104} and result["sourceFacts"]:
        from . import paired_catalog, paired_study, ports_probe
        if (number, result["sourceFacts"]["contract"]) in ports_probe.MODELS.values():
            path, rules = paired_catalog.rules(paired_study.ROOT, number, lang)
            pack = paired_study.ROOT.relative_to(evidence.ROOT.parents[1]).as_posix() + "/" + path
            result.update(pack=pack, rules=rules)
    if number in {231, 238, 240} and result["sourceFacts"]:
        from . import palette_study, tiles_probe
        if result["sourceFacts"]["contract"] == tiles_probe.METRICS[number][1]:
            path, rules = palette_study.rules(palette_study.ROOT, lang)
            pack = palette_study.ROOT.relative_to(evidence.ROOT.parents[1]).as_posix() + "/" + path
            result.update(pack=pack, rules=rules)
    if number in {407, 834} and result["sourceFacts"]:
        from . import nest_study
        contract = nest_study.BOARDS[number][1]
        active = result["sourceFacts"]["contract"] == contract
        if not active:
            info = json.loads((folder / "coverage.json").read_bytes())
            extra = [x for x in info.get("classroom", {}).get("supplemental", [])
                     if (x.get("cwe"), x.get("language"), x.get("contract")) == (number, lang, contract)]
            if extra:
                _check(len(extra) == 1, "duplicate supplemental fact")
                result["supplementalFacts"] = extra
                active = True
        if active:
            path, rules = nest_study.rules(nest_study.ROOT, lang)
            pack = nest_study.ROOT.relative_to(evidence.ROOT.parents[1]).as_posix() + "/" + path
            if "supplementalFacts" in result:
                result["supplementalLocator"] = dict(pack=pack, rules=rules)
            else:
                result.update(pack=pack, rules=rules)
    if folder == CURRENT:
        from . import layers
        additional = layers.entries().get((number, lang))
        if additional:
            _check(all(f["previous"] == result["exerciseStatus"] for f in additional),
                   "changed primary observation")
            result["additionalFacts"] = additional
            result["strongestStatus"] = "fact"
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cwe", nargs="?")
    cli.add_argument("language", nargs="?")
    cli.add_argument("--csv", action="store_true", help="export all current rows")
    args = cli.parse_args()
    if bool(args.cwe) != bool(args.language) or (args.csv and args.cwe):
        cli.error("supply a number and a grammar, --csv, or neither")
    try:
        if args.cwe:
            result = _json(lookup(int(args.cwe.upper().removeprefix("CWE-")), args.language))
        else:
            rows, _ = assemble()
            raw = export(rows)
            result = raw if args.csv else _json(dict(summarize(rows), csvSha256=sha256(raw).hexdigest(),
                                                     evidenceNames=inventory.EVIDENCE))
    except (OSError, KeyError, ValueError) as exc:
        cli.error(str(exc))
    sys.stdout.buffer.write(result)


if __name__ == "__main__":
    main()
