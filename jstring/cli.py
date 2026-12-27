"""Read only explicitly named source files and emit JSON values."""

import argparse
import json
import os
import sys
from collections import defaultdict
from collections.abc import Iterator
from itertools import islice
from pathlib import Path
from typing import TextIO

from .engine import Evaluator
from .languages import LANGUAGES, canonical
from .model import Value, unknown
from .records import _bindings, _query, _records


def _render(value: Value, names: dict[str, str] | None) -> dict:
    data = value.to_dict(explain=names is not None)
    if names is not None:
        for item in data["explanation"]["steps"]:
            if "file" in item:
                item["file"] = names[item["file"]]
    return data


def _annotate(
    stream: TextIO, captures: str | dict[str, str], sources: dict[str, bytes], evaluator: Evaluator,
    names: dict[str, str] | None = None,
) -> Iterator[dict]:
    records = enumerate(_records(stream), 1)
    while batch := list(islice(records, 1024)):
        grouped = defaultdict(list)
        for number, row in batch:
            if not isinstance(row, dict):
                raise ValueError(f"record {number} must be an object")
            if "stringValue" in row:
                raise ValueError(f"record {number} already has a stringValue field")
            try:
                file = row.get("file")
                path = os.path.abspath(file) if isinstance(file, str) else None
                if path not in sources:
                    raise ValueError("file not provided")
                _, _, query = _query(row, captures, sources[path])
                if "language" in row and evaluator.language_of(path) is not None:
                    if canonical(row["language"]) != evaluator.language_of(path):
                        raise ValueError("record language differs from source language")
            except ValueError as exc:
                row["stringValue"] = _render(unknown(str(exc)), names)
            else:
                grouped[path].append((row, query))
        for path, items in grouped.items():
            values = evaluator.at_many(path, [query for _, query in items])
            for (row, _), value in zip(items, values, strict=True):
                row["stringValue"] = _render(value, names)
        for _, row in batch:
            yield row


def main(argv=None) -> int:
    prog = "source-flow" if Path(sys.argv[0]).stem == "source-flow" else "jstring"
    parser = argparse.ArgumentParser(prog=prog, description="Inspect selected facts in UTF-8 source.")
    commands = parser.add_subparsers(dest="command", required=True)
    at = commands.add_parser(
        "at", help="evaluate one expression",
        description="Use --start and --end for a byte range or --line and --column for a position.",
    )
    at.add_argument("file", metavar="FILE")
    position = at.add_mutually_exclusive_group(required=True)
    position.add_argument("--start", type=int, help="inclusive byte offset, starting at 0")
    at.add_argument("--end", type=int, help="exclusive byte offset")
    position.add_argument("--line", type=int, help="line number, starting at 1")
    at.add_argument("--column", type=int, help="Unicode character column, starting at 1")
    at.add_argument(
        "--with-source", metavar="FILE", nargs="+", action="extend", default=[],
        help="explicit companion sources for resolving constants and simple functions",
    )
    annotate = commands.add_parser(
        "annotate", help="add stringValue to existing ast-grep records",
        description="Read a JSON array or NDJSON from stdin. Write one annotated JSON object per line.",
    )
    annotate.add_argument("files", nargs="+", metavar="FILE")
    capture = annotate.add_mutually_exclusive_group(required=True)
    capture.add_argument("--capture", metavar="LABEL", help="single capture name for all records, e.g. TITLE")
    capture.add_argument(
        "--bindings", metavar="MAP.json",
        help='UTF-8 JSON mapping each ruleId to a single capture name, e.g. {"ui-caption":"TITLE"}',
    )
    for command in (at, annotate):
        command.add_argument("--explain", action="store_true",
                             help="include the operations and source positions used to infer each value")
        command.add_argument("--lang", type=canonical, choices=LANGUAGES,
                             help="override extension detection for the input file(s)")
    from .review_cli import add_review
    add_review(commands)
    args = parser.parse_args(argv)
    if args.command == "at":
        if args.start is not None:
            if args.column is not None or args.end is None or not 0 <= args.start < args.end:
                parser.error("use --start and --end with 0 <= start < end")
        elif args.end is not None or args.column is None or min(args.line, args.column) < 1:
            parser.error("use --line and --column with positive integers")
        args.files = [args.file, *args.with_source]

    try:
        if args.command == "review":
            return args.run(args)
        sources = {os.path.abspath(name): Path(name).read_bytes() for name in args.files}
        overrides = {}
        if args.lang:
            files = [args.file] if args.command == "at" else args.files
            overrides = {os.path.abspath(name): args.lang for name in files}
        evaluator = Evaluator(sources, languages=overrides, explain=args.explain)
        names = None
        if args.explain:
            names = {}
            for index, path in enumerate(sources, 1):
                # Keep evidence relocatable, without adding absolute host paths.
                p = Path(path)
                names[path] = (p.relative_to(Path.cwd()).as_posix() if p.is_relative_to(Path.cwd())
                               else f"@{index}/{p.name}")
        if args.command == "at":
            path = os.path.abspath(args.file)
            if args.start is not None:
                value = evaluator.at(path, args.start, args.end)
            else:
                value = evaluator.at_position(path, args.line, args.column)
            print(json.dumps(_render(value, names), ensure_ascii=False))
        else:
            captures = args.capture if args.bindings is None else _bindings(args.bindings)
            for row in _annotate(sys.stdin, captures, sources, evaluator, names):
                data = json.dumps(row, ensure_ascii=False, allow_nan=False)
                # Keep any unpaired surrogates from the input escaped in JSON.
                print(data.encode("utf-8", "backslashreplace").decode("utf-8"))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    except RecursionError:
        parser.error("input nested too deeply")
    return 0
