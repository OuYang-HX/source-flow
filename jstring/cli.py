"""Read only explicitly named source files and emit JSON values."""

import argparse
import json
import os
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import TextIO

from .engine import JAVA_INDEXES, Evaluator
from .inspection import DEFAULT_FACTS, FACTS_HELP, Inspector, select_facts
from .languages import LANGUAGES, canonical
from .model import Value, unknown
from .records import _batches, _bindings, _records, _verified


def _render(value: Value, names: dict[str, str] | None) -> dict:
    data = value.to_dict(explain=names is not None)
    if names is not None:
        for item in data["explanation"]["steps"]:
            if "file" in item:
                item["file"] = names[item["file"]]
    return data


def _source_names(sources):
    """Keep evidence relocatable without adding absolute host paths."""
    names = {}
    cwd = Path.cwd()
    for index, path in enumerate(sources, 1):
        p = Path(path)
        names[path] = p.relative_to(cwd).as_posix() if p.is_relative_to(cwd) else f"@{index}/{p.name}"
    return names


def _local_paths(obj, names):
    """Relocate evidence without rewriting arbitrary keys in literal objects."""
    if isinstance(obj, list):
        for item in obj:
            _local_paths(item, names)
    elif isinstance(obj, dict):
        for key in ("file", "callerFile", "calleeFile"):
            if key in obj:
                obj[key] = names.get(obj[key], obj[key])
        for key, item in obj.items():
            if key != "value" or "kind" not in obj:
                _local_paths(item, names)
    return obj


def _annotate(
    stream: TextIO, captures: str | dict[str, str] | None, sources: dict[str, bytes], evaluator: Evaluator,
    names: dict[str, str] | None = None, *, inspector=None, facts=None, check_operator=False, window=None,
) -> Iterator[dict]:
    field = "analysis" if inspector else "stringValue"
    records = enumerate(_records(stream), 1)
    for inspector, batch in _batches(records, inspector, window):
        grouped = defaultdict(list)
        for number, row in batch:
            if not isinstance(row, dict):
                raise ValueError(f"record {number} must be an object")
            if field in row:
                raise ValueError(f"record {number} already has a {field} field")
            try:
                file = row.get("file")
                path = os.path.abspath(file) if isinstance(file, str) else None
                if path not in sources:
                    raise ValueError("file not provided")
                query = _verified(row, captures, sources[path], evaluator.language_of(path))
            except ValueError as exc:
                row[field] = ({"error": str(exc)} if inspector
                              else _render(unknown(str(exc)), names))
            else:
                grouped[path].append((row, query))
        for path, items in grouped.items():
            if inspector:
                spans = [q[:2] for _, q in items]
                if check_operator:
                    values = inspector.screen_operators(path, spans, fact=facts[0])
                else:
                    values = inspector.at_many(path, spans, facts=facts)
            else:
                values = evaluator.at_many(path, [query for _, query in items])
            for (row, _), value in zip(items, values, strict=True):
                row[field] = _local_paths(value, names) if inspector else _render(value, names)
        for _, row in batch:
            yield row


def _location_args(at):
    at.add_argument("file", metavar="FILE")
    position = at.add_mutually_exclusive_group(required=True)
    position.add_argument("--start", type=int, help="inclusive byte offset, starting at 0")
    at.add_argument("--end", type=int, help="exclusive byte offset")
    position.add_argument("--line", type=int, help="line number, starting at 1")
    at.add_argument("--column", type=int, help="Unicode character column, starting at 1")
    at.add_argument(
        "--with-source", metavar="FILE", nargs="+", action="extend", default=[],
        help="explicit companion source files",
    )


def main(argv=None) -> int:
    prog = "source-flow" if Path(sys.argv[0]).stem == "source-flow" else "jstring"
    parser = argparse.ArgumentParser(prog=prog, description="Inspect selected facts in UTF-8 source.")
    commands = parser.add_subparsers(dest="command", required=True)
    catalog = commands.add_parser("capabilities", help="list facts, strict reasons and review contracts as JSON")
    catalog.add_argument("--fact", metavar="NAME", help="show one exact fact name")
    at = commands.add_parser(
        "at", help="evaluate one expression",
        description="Use --start and --end for a byte range or --line and --column for a position.",
    )
    inspect = commands.add_parser("inspect", help="inspect syntax, flow, values, parameters and aliases")
    inspect.add_argument("--unit", action="store_true", help="inspect the enclosing function at a position")
    inspect.add_argument("--contract", metavar="JSON", help="explicit project requirement for one exact fact")
    inspect.add_argument("--text-unit", choices=("unicode-scalars", "utf8-bytes", "utf16-units"),
                         help="compare a selected length expression with this explicit counting unit")
    for item in (at, inspect):
        _location_args(item)
    annotate = commands.add_parser(
        "annotate", help="add stringValue or selected analysis to existing ast-grep records",
        description="Read a JSON array or NDJSON from stdin. Write one annotated JSON object per line.",
    )

    annotate.add_argument("files", nargs="+", metavar="FILE")
    capture = annotate.add_mutually_exclusive_group(required=True)
    capture.add_argument("--match", action="store_true", help="inspect the entire validated match span")
    annotate.add_argument("--check-operator", action="store_true",
                          help="mark unrelated operators for shifts, shift_operands or quotients, retaining all rows")
    capture.add_argument("--capture", metavar="LABEL", help="single capture name for all records, e.g. TITLE")
    capture.add_argument(
        "--bindings", metavar="MAP.json",
        help='UTF-8 JSON mapping each ruleId to a single capture name, e.g. {"ui-caption":"TITLE"}',
    )
    decide = commands.add_parser(
        "decide", help="answer one selected fact per UTF-8 NDJSON line",
        description="Read file, start and end byte offsets, fact, optional contract and text per line.",
    )
    decide.add_argument("files", nargs="+", metavar="FILE")
    decide.add_argument("--ast-grep", metavar="FACT",
                        help="read ast-grep JSON lines and request this one fact for each match")
    decide.add_argument("--capture", metavar="NAME",
                        help="select a single named capture inside each --ast-grep match")
    decide.add_argument("--contract", metavar="JSON",
                        help="use one explicit contract for all --ast-grep matches")
    decide.add_argument("--interactive", action="store_true",
                        help="answer and flush each line before reading the next one")
    decide.add_argument("--window", type=int, default=256,
                        help="reset analysis caches every N physical lines (1-2048, default 256)")
    for command in (inspect, annotate):
        command.add_argument("--facts", help=FACTS_HELP)
    for command in (inspect, annotate, decide):
        command.add_argument("--java-index", choices=JAVA_INDEXES, default="syntax",
                             help="budget Java direct calls by syntax nodes or stored declarations")
    annotate.add_argument("--window", type=int, help="start a fresh analysis cache every N records (1-2048)")
    for command in (at, annotate):
        command.add_argument("--explain", action="store_true",
                             help="include the operations and source positions used to infer each value")
    for command in (at, inspect, annotate, decide):
        command.add_argument("--lang", type=canonical, choices=LANGUAGES,
                             help="override extension detection for the input file(s)")
    from .review_cli import add_review
    add_review(commands)
    from .review_delta import add_scope
    add_scope(commands)
    args = parser.parse_args(argv)
    if args.command == "decide":
        from .decide_cli import run
        return run(args, parser)
    if args.command in {"at", "inspect"}:
        if args.start is not None:
            if getattr(args, "unit", False):
                parser.error("--unit requires --line and --column")
            if args.column is not None or args.end is None or not 0 <= args.start < args.end:
                parser.error("use --start and --end with 0 <= start < end")
        elif args.end is not None or args.column is None or min(args.line, args.column) < 1:
            parser.error("use --line and --column with positive integers")
        args.files = [args.file, *args.with_source]

    try:
        if args.command == "capabilities":
            from .capabilities import capabilities
            print(json.dumps(capabilities(args.fact), sort_keys=True))
            return 0
        if args.command in ("review", "review-scope"):
            return args.run(args)
        inspector = None
        facts = None
        if args.command == "inspect" or getattr(args, "facts", None) is not None:
            facts = select_facts(args.facts if args.facts is not None else DEFAULT_FACTS)
        if (args.command == "annotate" and args.check_operator
                and facts not in (("shifts",), ("shift_operands",), ("quotients",))):
            raise ValueError("--check-operator requires --facts shifts, shift_operands or quotients")
        if (args.command == "inspect" and args.text_unit
                and (facts != ("text_units",) or args.start is None)):
            raise ValueError("--text-unit requires --start, --end and --facts text_units")
        if args.command == "inspect" and args.contract is not None:
            if args.text_unit or args.start is None or len(facts) != 1:
                raise ValueError("--contract requires --start, --end and one fact without --text-unit")
            from .contracts import parse
            requirement = parse(args.contract)
        sources = {os.path.abspath(name): Path(name).read_bytes() for name in args.files}
        overrides = {}
        if args.lang:
            files = [args.file] if args.command in {"at", "inspect"} else args.files
            overrides = {os.path.abspath(name): args.lang for name in files}
        explain = bool(facts) or getattr(args, "explain", False)
        java_index = getattr(args, "java_index", "syntax")
        if java_index != "syntax" and not facts:
            raise ValueError("--java-index declarations requires analysis facts")
        evaluator = Evaluator(sources, languages=overrides, explain=explain, java_index=java_index)
        if facts:
            inspector = Inspector(evaluator)
        names = _source_names(sources) if explain else None
        if args.command == "inspect":
            path = os.path.abspath(args.file)
            if args.contract is not None:
                result = inspector.assess(path, args.start, args.end, fact=facts[0], contract=requirement)
            elif args.text_unit:
                result = inspector.measure_text(path, args.start, args.end, required_unit=args.text_unit)
            elif args.start is not None:
                result = inspector.at(path, args.start, args.end, facts=facts)
            else:
                result = inspector.at_position(path, args.line, args.column, facts=facts, unit=args.unit)
            print(json.dumps(_local_paths(result, names), ensure_ascii=False, allow_nan=False))
        elif args.command == "at":
            path = os.path.abspath(args.file)
            if args.start is not None:
                value = evaluator.at(path, args.start, args.end)
            else:
                value = evaluator.at_position(path, args.line, args.column)
            print(json.dumps(_render(value, names), ensure_ascii=False))
        else:
            captures = args.capture if args.bindings is None else _bindings(args.bindings)
            for row in _annotate(sys.stdin, captures, sources, evaluator, names,
                                 inspector=inspector, facts=facts, check_operator=args.check_operator,
                                 window=args.window):
                data = json.dumps(row, ensure_ascii=False, allow_nan=False)
                # Keep any unpaired surrogates from the input escaped in JSON.
                print(data.encode("utf-8", "backslashreplace").decode("utf-8"))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    except RecursionError:
        parser.error("input nested too deeply")
    return 0
