"""Look up one published exercise offline. No CLI tools or external archives required."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import sys

from jstring.languages import canonical

from . import inventory, matrix, syntax_checks

CATALOG = Path(__file__).with_name("results") / "catalog"


def _row(table, number):
    with (CATALOG / table).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if int(row["cwe"]) == number:
                return row
    raise ValueError(f"CWE-{number} is not a Weakness entry in this catalog")


def lookup(number, language):
    """Return status and evidence for one row and grammar, including exclusions."""
    lang = canonical(language)
    row = _row("matrix.csv", number)
    detail = _row("inventory.csv", number)
    status = row[lang]
    result = dict(cwe=number, language=lang, status=status, exercise=row["exercise"],
                  evidence=inventory.EVIDENCE[row["primaryEvidence"]], definition=detail["definition"],
                  languageIndependent=bool(int(row["languageIndependent"])),
                  explicitlyNamed=lang in detail["projectLanguagesNamed"].split("|"), rules=[])
    if status == "outside":
        result["reason"] = matrix.outside(number, lang)
    if status not in {"pair", "juliet"}:
        return result

    file = "juliet-java.yml" if status == "juliet" else f"rules/{lang}.yml"
    docs = (CATALOG / file).read_text("utf-8").strip().split("\n---\n")
    field = "scoringRules" if status == "juliet" else "syntaxPairs"
    wanted = set(detail[field].split("|"))
    if status == "pair":
        pairs, bundles = syntax_checks.load_pairs()
        verified = json.loads((CATALOG / "inventory.json").read_bytes())["verification"]
        if syntax_checks.fingerprint(pairs, bundles) != verified["sha256"]:
            raise ValueError("example source differs from the published snapshot")
        wanted = {tag for tag in wanted if pairs[tag].language == matrix.GRAMMARS[lang]}
        if docs != bundles[matrix.GRAMMARS[lang]]:
            raise ValueError("YAML differs from the published examples")
    elif (CATALOG / file).read_text("utf-8") != inventory.probe.rule_text():
        raise ValueError("Juliet rules differ from the published snapshot")

    for doc in docs:
        tag, = re.findall(r"(?m)^id: (\S+)$", doc)
        if tag not in wanted:
            continue
        item = dict(id=tag, yaml=doc.strip() + "\n")
        if status == "pair":
            p = pairs[tag]
            item.update(positive=p.positive, negative=p.negative, focus=p.focus, boundary=p.boundary,
                        node=verified["nodeKinds"][tag], incompleteFacts=verified["incompleteFacts"].get(tag, []))
        result["rules"].append(item)
    if not wanted or len(wanted) != len(result["rules"]):
        raise ValueError("incomplete rule index")
    result["pack"] = file
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cwe", help="number or CWE-number")
    cli.add_argument("language", help="Source Flow grammar or alias")
    cli.add_argument("--yaml", action="store_true", help="only the selected rule documents")
    args = cli.parse_args(argv)
    try:
        number = int(args.cwe.upper().removeprefix("CWE-"))
        row = lookup(number, args.language)
    except (OSError, ValueError, KeyError) as exc:
        cli.error(str(exc))
    if args.yaml:
        if not row["rules"]:
            cli.error(f"CWE-{number} / {row['language']}: {row['status']}, no published rule")
        text = "---\n".join(r["yaml"] for r in row["rules"])
    else:
        text = json.dumps(row, indent=2, ensure_ascii=False) + "\n"
    sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
