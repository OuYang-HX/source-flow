"""Find the earliest matching published fact row without running an analyzer.

The ledger links classroom claims to their recorded evidence. A link to the
study that checked positions is not an assertion that a dedicated rule for
that number exists. Direct selections, shared syntax checks and stronger
scores have different meanings.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import io
import sys

from jstring.languages import canonical
from . import catalog
from .replay import _check, _json
from .scaling import digest, read

# Directory, study, how the teaching positions were obtained.
STUDIES = (
    ("advanced", "advanced.md", "by-contract"),
    ("contexts", "contextual.md", "given-position"),
    ("lexical", "lexical.md", "given-position"),
    ("structural", "structural.md", "given-position"),
    ("portable", "portable.md", "given-position"),
    ("selected", "selected.md", "given-position"),
    ("origins", "origins.md", "given-position"),
    ("routes", "routes.md", "syntax-check"),
    ("storage", "storage.md", "syntax-check"),
    ("partitions", "partitions.md", "syntax-check"),
    ("numeric", "numeric.md", "syntax-check"),
    ("positions", "positions.md", "syntax-check"),
    ("paths", "paths.md", "syntax-check"),
    ("finite", "finite.md", "syntax-check"),
    ("projections", "projections.md", "syntax-check"),
    ("batches", "batches.md", "prior-check"),
    ("joins", "joins.md", "syntax-check"),
    ("totals", "totals.md", "syntax-check"),
    ("decisions", "decisions.md", "prior-check"),
    ("transfers", "transfers.md", "syntax-check"),
    ("assertions", "assertions.md", "syntax-check"),
    ("nest", "nests.md", "syntax-check"),
    ("palette", "palettes.md", "syntax-check"),
    ("tiles", "tiles.md", "syntax-check"),
    ("badge", "badge.md", "syntax-check"),
    ("gouache", "gouache.md", "syntax-check"),
)


def _check_transition(previous, current):
    _check(all(current.get(k) == value for k, value in previous.items()),
           "a published fact was removed or changed")


def _selection(mode, fact):
    if mode != "by-contract":
        return mode
    if fact["contract"] in {"multi-module-cycle", "horizontal-layer-skip"}:
        return "graph"
    if fact["contract"] in {
        "documented-layer-count", "documented-dependencies", "documented-manager",
        "documented-resource-sites", "documented-single-layer", "documented-adapter-placement",
    }:
        return "design"
    _check(fact["contract"] in {
        "signed-to-unsigned", "unsigned-to-signed", "automatic-scalar-initialization",
        "local-read-before-initialization", "integer-value-change", "argument-count-out-of-range",
        "persistent-counted-loop", "shift-count-domain",
    }, "unclassified early fact")
    return "syntax-check"


def _rows(table, current, previous, study, mode):
    root = study.parents[2]
    filename = table.relative_to(root).as_posix()
    document = study.relative_to(root).as_posix()
    checksum = digest(table)
    with table.open(encoding="utf-8", newline="") as stream:
        for number, row in enumerate(csv.DictReader(stream), start=1):
            key = int(row["cwe"]), row["language"]
            if key in previous:
                continue
            fact = current[key]
            _check({k: str(v) for k, v in fact.items()} == row, "inconsistent table")
            yield dict(**fact, firstTable=filename, dataRow=number, tableSha256=checksum,
                       study=document, selection=_selection(mode, fact))


def _entries(parent, stop):
    initial = parent / "initial" / "quality13-facts.csv"
    previous = catalog._index(catalog._records(initial, {"language", "contract"}),
                              lambda row: (row["cwe"], row["language"]))
    _check(len(previous) == 27, "unexpected initial table size")
    _check((parent.parent / "README.md").is_file(), "missing initial document")
    yield from _rows(initial, previous, {}, parent.parent / "README.md", "by-contract")
    for name, study, mode in STUDIES:
        folder = parent / name
        table = folder / "facts.csv"
        current = catalog._published(folder)
        _check_transition(previous, current)
        _check((parent.parent / study).is_file(), "missing study document")
        yield from _rows(table, current, previous, parent.parent / study, mode)
        if name == stop:
            return
        previous = current
    raise ValueError("unregistered table")


def entries(folder=catalog.ROOT):
    rows = sorted(_entries(folder.parent, folder.name), key=lambda r: (r["cwe"], r["language"]))
    keys = {(row["cwe"], row["language"]) for row in rows}
    current = catalog._published(folder)
    _check(len(keys) == len(rows) and keys == current.keys(), "missing or duplicate origin")
    return rows


def lookup(number, language, folder=catalog.ROOT):
    lang = canonical(language)
    result = catalog.lookup(number, lang, folder)
    key = number, lang
    first = next((r for r in entries(folder) if (r["cwe"], r["language"]) == key), None)
    _check(bool(first) == bool(result["sourceFacts"]), "fact mismatch")
    return dict(result, factHistory=first)


def export(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def summary(rows, folder=catalog.ROOT):
    previous = read(folder / "coverage.json").get("classroom", {}).get("supplemental", [])
    return dict(firstTables=Counter(row["firstTable"] for row in rows),
                selection=Counter(row["selection"] for row in rows),
                factCells=len(rows), distinctNumbers=len({r["cwe"] for r in rows}),
                supplementalRecords=len(previous))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cwe", nargs="?")
    cli.add_argument("language", nargs="?")
    cli.add_argument("--csv", action="store_true", help="only conditional facts, one row per measured cell")
    args = cli.parse_args(argv)
    if (args.cwe is None) != (args.language is None) or args.csv and args.cwe is not None:
        cli.error("supply one CWE and grammar, --csv, or neither")
    try:
        if args.cwe is not None:
            payload = _json(lookup(int(args.cwe.upper().removeprefix("CWE-")), args.language))
        else:
            rows = entries()
            payload = export(rows) if args.csv else _json(summary(rows))
    except (ValueError, OSError, KeyError) as exc:
        cli.error(str(exc))
    sys.stdout.buffer.write(payload)


if __name__ == "__main__":
    main()
