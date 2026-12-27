"""Git and ast-grep input adapter for the review command."""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

from .records import _bindings, _records


def add_review(commands):
    cmd = commands.add_parser(
        "review", help="compare selected ast-grep records in local Git snapshots",
        description="Check selected facts at exact local commits without checking out either tree.",
    )
    cmd.set_defaults(run=_run)
    cmd.add_argument("--repo", type=Path, default=Path("."), help="local Git repository")
    cmd.add_argument("--base", help="exact baseline commit; omit for an empty baseline")
    cmd.add_argument("--head", default="HEAD", help="exact head commit (default HEAD)")
    cmd.add_argument("--before", metavar="FILE", help="baseline JSON/NDJSON for paired comparison")
    cmd.add_argument("--after", metavar="FILE", default="-", help="head JSON/NDJSON (default stdin)")
    mapping = cmd.add_mutually_exclusive_group(required=True)
    mapping.add_argument("--capture", help="single capture name, e.g. TITLE")
    mapping.add_argument("--bindings", help="JSON mapping each ruleId to a capture name")
    cmd.add_argument("--format", choices=("report", "context", "context-pages"), default="report")
    cmd.add_argument("--include-values", action="store_true", help="show string values in report only")
    cmd.add_argument("--context-bytes", type=int, default=65536, help="context size including LF")
    cmd.add_argument("--max-files", type=int, default=256, help="limit on distinct file paths")
    cmd.add_argument("--max-bytes", type=int, default=8 * 1024**2, help="combined source bytes")
    cmd.add_argument("--input-bytes", type=int, default=8 * 1024**2, help="combined JSON input bytes")
    cmd.add_argument("--max-records", type=int, default=2048, help="combined match count")
    cmd.add_argument("--git-timeout", type=float, default=10.0, help="total Git read time in seconds")
    cmd.add_argument("files", nargs="+", metavar="FILE", help="source paths relative to the Git root")


def _run(args) -> int:
    from .git_snapshot import read_pair
    from .review import review
    from .review_context import context_json, context_pages

    if args.before is not None and args.base is None:
        raise ValueError("--before requires --base")
    if args.format != "report" and args.include_values:
        raise ValueError("--include-values is only available for --format report")
    if min(args.input_bytes, args.max_records, args.context_bytes) <= 0:
        raise ValueError("review limits must be positive")
    if [args.before, args.after, args.bindings].count("-") > 1:
        raise ValueError("only one JSON input can use stdin")
    remaining = args.input_bytes

    def read(name):
        nonlocal remaining
        if name == "-":
            stream = getattr(sys.stdin, "buffer", sys.stdin)
            data = stream.read(remaining + 1)
            if isinstance(data, str):
                data = data.encode("utf-8")
        else:
            with Path(name).open("rb") as stream:
                data = stream.read(remaining + 1)
        remaining -= len(data)
        if remaining < 0:
            raise ValueError("JSON input byte limit exceeded")
        return data

    def records(name):
        try:
            yield from _records(io.StringIO(read(name).decode("utf-8")))
        except ValueError as exc:
            raise ValueError(f"invalid records in {name}: {exc}") from exc

    pair = read_pair(args.repo, args.base, args.head, args.files, max_files=args.max_files,
                     max_bytes=args.max_bytes, timeout=args.git_timeout)
    captures = args.capture
    if args.bindings is not None:
        captures = _bindings(args.bindings, data_bytes=read(args.bindings))
    report = review(pair.before if args.base is not None else None, pair.after, records(args.after),
                    before_records=records(args.before) if args.before is not None else None,
                    captures=captures, include_values=args.include_values, max_records=args.max_records)
    report.update(base=pair.base_id, head=pair.head_id)
    if args.format == "context":
        output = context_json(report, max_bytes=args.context_bytes)
    elif args.format == "context-pages":
        # Validate all pages before emitting the first, avoiding partial output.
        output = b"".join(context_pages(report, max_bytes=args.context_bytes))
    else:
        output = (json.dumps(report, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    # Keep the size contract on Windows too, where text mode may translate LF.
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(output)
    else:
        sys.stdout.write(output.decode("utf-8"))
    return 0
