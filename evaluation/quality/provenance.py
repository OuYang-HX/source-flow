"""Follow a conditional fact back to its first published table, including the 0.59 archive."""
from __future__ import annotations

import argparse
import sys

from jstring.languages import canonical
from . import catalog, fact_history as archive
from .replay import _check, _json

STUDIES = (
    ("pastel", "pastel.md", "syntax-check"),
    ("ochre", "ochre.md", "syntax-check"),
    ("atlas", "atlas.md", "syntax-check"),
    ("paired", "paired.md", "syntax-check"),
    ("easel", "easel.md", "syntax-check"),
)


def entries(folder=catalog.CURRENT):
    if folder.name not in {name for name, _, _ in STUDIES}:
        return archive.entries(folder)
    initial = folder.parent / catalog.ROOT.name
    rows = archive.entries(initial)
    previous = catalog._published(initial)
    for name, study, mode in STUDIES:
        location = folder.parent / name
        document = folder.parent.parent / study
        current = catalog._published(location)
        archive._check_transition(previous, current)
        _check(document.is_file(), "missing study document")
        rows.extend(archive._rows(location / "facts.csv", current, previous, document, mode))
        keys = {(r["cwe"], r["language"]) for r in rows}
        _check(len(keys) == len(rows) and keys == current.keys(), "missing or duplicate origin")
        if name == folder.name:
            return sorted(rows, key=lambda r: (r["cwe"], r["language"]))
        previous = current
    raise ValueError("unregistered table")


def lookup(number, language, folder=catalog.CURRENT):
    lang = canonical(language)
    result = catalog.lookup(number, lang, folder)
    record = next((r for r in entries(folder) if (r["cwe"], r["language"]) == (number, lang)), None)
    _check(bool(record) == bool(result["sourceFacts"]), "fact mismatch")
    return dict(result, factHistory=record)


def summary(rows, folder=catalog.CURRENT):
    return archive.summary(rows, folder)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cwe", nargs="?")
    cli.add_argument("language", nargs="?")
    cli.add_argument("--csv", action="store_true", help="export origins for all current conditional facts")
    args = cli.parse_args(argv)
    if (args.cwe is None) != (args.language is None) or args.csv and args.cwe is not None:
        cli.error("supply one CWE and grammar, --csv, or neither")
    try:
        if args.cwe is not None:
            data = lookup(int(args.cwe.upper().removeprefix("CWE-")), args.language)
            payload = _json(data)
        else:
            rows = entries()
            payload = archive.export(rows) if args.csv else _json(summary(rows))
    except (OSError, ValueError, KeyError) as exc:
        cli.error(str(exc))
    sys.stdout.buffer.write(payload)


if __name__ == "__main__":
    main()
