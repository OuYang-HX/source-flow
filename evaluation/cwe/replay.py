"""Replay the frozen #111 protocol with or without Java primitive field reads.

The observer records scanner input and output *before* Source Flow sees either.
Only the control arm substitutes an unknown result for the field lookup.
"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

import jstring
from jstring.symbols import Symbols

from . import full
from .compare import _check

SOURCES = ("experiment", "probe", "measure", "operations", "scenarios", "scoring", "full", "suite")
PROTOCOL = "bea11dd52752f352b5453a83c66a448c2d77bab01de162b1f33fd0a253de3a21"
RULES = "027e1b185566d23c7d3d05ea9e5aa9a96d182b6201a2ad8a1069070330eec68c"


def protocol():
    root = Path(__file__).parent
    files = ((root / (name + ".py")).read_text(encoding="utf-8").encode() for name in SOURCES)
    _check(sha256(b"".join(files)).hexdigest() == PROTOCOL, "changed #111 protocol")
    _check(sha256(full.rule_text().encode()).hexdigest() == RULES, "changed #111 rules")
    return PROTOCOL


def engine_digest():
    """Include module names and LF-normalized sources, independent of checkout paths."""
    root = Path(jstring.__file__).parent
    digest = sha256()
    for path in sorted(root.rglob("*.py"), key=lambda p: p.relative_to(root).as_posix()):
        name = path.relative_to(root).as_posix()
        source = path.read_text(encoding="utf-8").encode()
        digest.update(full._encode([name, sha256(source).hexdigest()]))
    return digest.hexdigest()


class Observer:
    def __init__(self, scan):
        self.scan = scan
        self.digest = sha256()
        self.files = self.captures = 0

    def __call__(self, executable, rule, root, sources):
        matches = self.scan(executable, rule, root, sources)
        _check(matches.keys() == sources.keys(), "missing or unexpected files")
        for name, raw in sources.items():
            positions = [(c.start, c.end, c.rule) for c in sorted(matches[name])]
            self.digest.update(full._encode([name, sha256(raw).hexdigest(), positions]))
            self.files += 1
            self.captures += len(positions)
        return matches


def run(archive, executable, output, *, control=False):
    frozen = protocol()
    engine = engine_digest()
    observer = Observer(full.scan)
    toggle = (patch.object(Symbols, "primitive_literal", lambda *args: None)
              if control else nullcontext())
    if output.exists() and any(output.iterdir()):
        raise ValueError("use a new or empty output directory")
    with patch.object(full, "scan", observer), toggle:
        report = full.run(archive, executable, output)
    _check(observer.files == report["dataset"]["java_files"], "file trace incomplete")
    _check(engine_digest() == engine and protocol() == frozen, "sources changed during replay")
    receipt = dict(schema=1, primitiveFields=not control, protocolSha256=frozen, engineSha256=engine,
                   inputSha256=observer.digest.hexdigest(), files=observer.files,
                   captures=observer.captures, ledgerSha256=report["ledgerSha256"])
    (output / "trace.json").write_bytes(full._encode(receipt))
    return receipt


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--juliet", type=Path, required=True)
    cli.add_argument("--ast-grep", default=os.environ.get("AST_GREP", "ast-grep"))
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--without-fields", action="store_true")
    args = cli.parse_args(argv)
    print(json.dumps(run(args.juliet, args.ast_grep, args.out, control=args.without_fields),
                     sort_keys=True))


if __name__ == "__main__":
    main()
