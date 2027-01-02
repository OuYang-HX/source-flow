"""Git and ast-grep input adapter for the review command."""
from __future__ import annotations

import io
import json
import sys
import tempfile
from pathlib import Path

from .engine import JAVA_INDEXES
from .inspection import FACTS_HELP
from .observation_names import INTEGER_CHANGES, REVIEW_QUESTIONS
from .records import _bindings, _records


def add_review(commands):
    cmd = commands.add_parser(
        "review", help="compare functions or selected ast-grep records in local Git snapshots",
        description="Check selected facts at exact local commits without checking out either tree.",
    )
    cmd.set_defaults(run=_run)
    cmd.add_argument("--repo", type=Path, default=Path("."), help="local Git repository")
    cmd.add_argument("--base", help="exact baseline commit; omit for an empty baseline")
    cmd.add_argument("--head", default="HEAD", help="exact head commit (default HEAD)")
    cmd.add_argument("--before", metavar="FILE", help="baseline JSON/NDJSON for paired comparison")
    cmd.add_argument("--after", metavar="FILE", help="head JSON/NDJSON (default stdin)")
    cmd.add_argument("--after-changes", action="store_true",
                     help="read complete baseline hits and only changed or added files' head hits under the same rules")
    cmd.add_argument("--scan-receipt", metavar="FILE",
                     help="check a producer's completion declaration against Git blobs and raw records")
    mapping = cmd.add_mutually_exclusive_group(required=True)
    mapping.add_argument("--units", action="store_true", help="compare functions without ast-grep input")
    cmd.add_argument("--facts", help=FACTS_HELP)
    cmd.add_argument("--contract", metavar="JSON",
                     help="one scalar contract for a supported fact on explicit matches")
    cmd.add_argument("--fragment-context", action="store_true",
                     help="show non-authoritative context for intact records in files with parse errors")
    cmd.add_argument("--pair-by-anchor", nargs="?", const="any", default=False,
                     choices=("any","identifier","literal"),
                     help="link unique single-leaf call edits as pending navigation hints")
    cmd.add_argument("--pair-by-context", action="store_true",
                     help="pair residual edits at unique exact positions with identical exterior source bytes")
    cmd.add_argument("--explain-origins", action="store_true",
                     help="add bounded source positions along input paths to pending context items")
    cmd.add_argument("--explain-differences", action="store_true",
                     help="show one bounded fact or evidence difference per pending pair")
    cmd.add_argument("--align-boolean-inputs", action="store_true",
                     help="compare paired Boolean rows by parameter position or SQL column name")
    cmd.add_argument("--align-observations", action="store_true",
                     help="compare finite text observations on corresponding inputs in paired reviews")
    cmd.add_argument("--align-text-origins", action="store_true",
                     help="compare closed text origins or linked text paths on the same inputs in paired reviews")
    cmd.add_argument("--align-text-parameters", action="store_true",
                     help="compare composed text using positionally aligned Boolean inputs in paired reviews")
    cmd.add_argument("--java-index", choices=JAVA_INDEXES, default="syntax",
                     help="budget Java direct calls by syntax nodes or stored declarations")
    cmd.add_argument("--incremental-syntax", action="store_true",
                     help="reparse small changes using copies of previous syntax trees")
    cmd.add_argument("--cache-dir", type=Path, help="private persistent cache for supported --units facts")
    cmd.add_argument("--stats", action="store_true", help="write evaluation counts as JSON on stderr")
    mapping.add_argument("--match", action="store_true", help="compare exact whole ast-grep matches")
    mapping.add_argument("--capture", help="single capture name, e.g. TITLE")
    mapping.add_argument("--plan", metavar="FILE", help="JSON mapping ruleId to a question or a list of up to eight questions")
    mapping.add_argument("--bindings", help="JSON mapping each ruleId to a capture name")
    cmd.add_argument("--format", choices=("report", "context", "context-pages"), default="report")
    cmd.add_argument("--queue", choices=("boolean-change", "text-change", "observation-change", "argument-inputs", "argument-bounds",
                                        "argument-agreement",
                                        *REVIEW_QUESTIONS),
                     help="context output only, defer answers to the selected question")
    cmd.add_argument("--spool-pages", action="store_true",
                     help="allow temporary files for context-pages output over 256 KiB")
    cmd.add_argument("--include-values", action="store_true", help="show values and numeric intervals in report only")
    cmd.add_argument("--context-bytes", type=int, default=65536, help="context size including LF")
    cmd.add_argument("--max-report-bytes", type=int, help="report size limit (32 MiB for schema v2)")
    cmd.add_argument("--max-files", type=int, default=256, help="limit on distinct file paths")
    cmd.add_argument("--max-bytes", type=int, default=8 * 1024**2, help="combined source bytes")
    cmd.add_argument("--input-bytes", type=int, default=8 * 1024**2, help="combined JSON input bytes")
    cmd.add_argument("--max-records", type=int, default=2048, help="combined match count")
    cmd.add_argument("--git-timeout", type=float, default=10.0, help="total Git read time in seconds")
    cmd.add_argument("--files-from", metavar="FILE",
                     help="read source paths from a UTF-8 JSON array instead of positional paths")
    cmd.add_argument("files", nargs="*", metavar="FILE", help="source paths relative to the Git root")


def _encode_report(report: dict, limit: int | None) -> bytes:
    """Avoid constructing an unbounded JSON string for repeated function graphs."""
    if report.get("kind")=="rule-plan":
        if limit is None:
            limit = 32 * 1024**2
        data = bytearray()
        encoder = json.JSONEncoder(ensure_ascii=False,allow_nan=False,separators=(",",":"))
        for part in encoder.iterencode(report):
            data.extend(part.encode("utf-8"))
            if len(data)>=limit:
                raise ValueError("report byte limit exceeded")
        data.extend(b"\n")
        return bytes(data)
    if limit is None and report["schemaVersion"] == 1:
        return (json.dumps(report, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    if limit is None:
        limit = 32 * 1024**2

    def encode(data):
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()

    data = bytearray(encode({k: v for k, v in report.items() if k != "items"})[:-1])
    data.extend(b',"items":[')
    for index, row in enumerate(report["items"]):
        if index:
            data.extend(b",")
        data.extend(encode(row))
        if len(data) > limit:
            raise ValueError("report byte limit exceeded")
    data.extend(b']}\n')
    if len(data) > limit:
        raise ValueError("report byte limit exceeded")
    return bytes(data)


def _run(args) -> int:
    from .git_snapshot import read_pair
    from .review import review
    from .review_context import context_json, context_pages

    if args.plan is not None and (args.facts is not None or args.contract is not None
            or args.queue is not None or args.align_text_parameters or args.align_text_origins
            or args.align_boolean_inputs or args.align_observations):
        raise ValueError("--plan supplies its own facts, contracts and queues without alignments")
    if args.cache_dir is not None and not args.units:
        raise ValueError("--cache-dir requires --units")
    if args.after_changes and (args.units or args.base is None or args.before is None):
        raise ValueError("--after-changes requires --base and --before with explicit matches")
    if args.units and args.scan_receipt is not None:
        raise ValueError("--scan-receipt requires explicit matches")
    if args.units and (args.before is not None or args.after is not None):
        raise ValueError("--units does not use --before or --after")
    if not args.units and args.after is None:
        args.after = "-"
    if args.before is not None and args.base is None:
        raise ValueError("--before requires --base")
    if args.format != "report" and args.include_values:
        raise ValueError("--include-values is only available for --format report")
    aligned_queues = {"boolean-change": args.align_boolean_inputs,
                      "text-change": args.align_text_parameters or args.align_text_origins,
                      "observation-change": args.align_observations}
    if args.queue in aligned_queues:
        aligned = aligned_queues[args.queue]
        if args.format == "report" or not aligned:
            raise ValueError("--queue requires context output and the corresponding alignment")
    if args.explain_origins and args.format == "report":
        raise ValueError("--explain-origins requires --format context or context-pages")
    if args.spool_pages and args.format != "context-pages":
        raise ValueError("--spool-pages requires --format context-pages")
    if min(args.input_bytes, args.max_records, args.context_bytes) <= 0:
        raise ValueError("review limits must be positive")
    if [args.before, args.after, args.bindings, args.scan_receipt, args.plan].count("-") > 1:
        raise ValueError("only one JSON input can use stdin")
    remaining = args.input_bytes
    contract = None
    if args.contract is not None:
        if args.units or args.facts is None:
            raise ValueError("--contract requires one --facts selection and explicit matches")
        from .contracts import parse
        contract = parse(args.contract)
        remaining -= len(args.contract.encode("utf-8"))
        if remaining < 0:
            raise ValueError("JSON input byte limit exceeded")

    if args.queue in REVIEW_QUESTIONS:
        required = {**INTEGER_CHANGES, "discarded-result":"routine_profile", "handle-observations":"handle_state",
                    "event-observations":"event_requirement"}.get(
            args.queue, args.queue.replace("-", "_"))
        if (args.format == "report" or args.facts != required or not isinstance(contract, dict)
                or any(aligned_queues.values())):
            raise ValueError(f"--queue {args.queue} requires a {required} contract and context output")

        if args.queue in {"handle-observations","event-observations"} and (
                contract.get("classify") != "markers" or not args.match):
            raise ValueError(f"--queue {args.queue} requires --match and explicit marker classification")
        if args.queue == "discarded-result" and contract != {"group":"snapshot-results"}:
            raise ValueError("--queue discarded-result requires the snapshot-results group")

    if args.queue in ("argument-inputs", "argument-bounds", "argument-agreement") and (
            args.format == "report" or args.facts != "argument_sources" or not isinstance(contract, dict)
            or contract.get("selection") != "argument" or any(aligned_queues.values())):
        raise ValueError(f"--queue {args.queue} requires a whole-argument components contract and context output")
    if args.queue == "argument-agreement" and contract.get("agreement") != "expressions":
        raise ValueError("--queue argument-agreement requires expression agreement")
    if args.queue == "argument-bounds" and "minParameter" not in contract:
        raise ValueError("--queue argument-bounds requires integer domain and allowed limits")

    def read(name, *, maximum=None):
        nonlocal remaining
        if name == "-":
            stream = getattr(sys.stdin, "buffer", sys.stdin)
            data = stream.read(remaining + 1)
            if isinstance(data, str):
                data = data.encode("utf-8")
        else:
            with Path(name).open("rb") as stream:
                data = stream.read((remaining if maximum is None else min(remaining, maximum)) + 1)
        remaining -= len(data)
        if remaining < 0:
            raise ValueError("JSON input byte limit exceeded")
        return data

    def records(name, data=None):
        try:
            yield from _records(io.StringIO((read(name) if data is None else data).decode("utf-8")))
        except ValueError as exc:
            if data is not None:
                raise ValueError("invalid record input for scan receipt") from None
            raise ValueError(f"invalid records in {name}: {exc}") from exc

    def collected(name, limit):
        data, rows = read(name), []
        for row in records(name, data):
            if len(rows) >= limit:
                raise ValueError("record limit exceeded")
            rows.append(row)
        return data, rows

    if args.plan is not None:
        from .review_plan import parse as parse_plan
        plan = parse_plan(read(args.plan, maximum=262144))
    files = args.files
    if args.files_from is not None:
        if files or args.files_from == "-":
            raise ValueError("--files-from requires a file and excludes positional paths")
        from .review_files import MAX_BYTES, decode
        files = decode(read(args.files_from, maximum=MAX_BYTES), args.max_files)
    if not files:
        raise ValueError("select at least one source path or use --files-from")
    pair = read_pair(args.repo, args.base, args.head, files, max_files=args.max_files,
                     max_bytes=args.max_bytes, timeout=args.git_timeout)
    captures = args.capture
    if args.bindings is not None:
        captures = _bindings(args.bindings, data_bytes=read(args.bindings))
    receipt = None
    if args.scan_receipt is None:
        current = None if args.units else records(args.after)
        earlier = records(args.before) if args.before is not None else None
    else:
        from .review_receipt import validate
        # Consume each input just once. Validate both sides and feed the very
        # same objects to review, even for stdin or mutable paths.
        data = read(args.scan_receipt)
        after_bytes, current = collected(args.after, args.max_records)
        before_bytes = earlier = None
        if args.before is not None:
            before_bytes, earlier = collected(args.before, args.max_records - len(current))
        receipt = validate(data, pair, before=before_bytes, after=after_bytes,
                           before_rows=earlier, after_rows=current, after_changes=args.after_changes)
        del data, before_bytes, after_bytes
    stats = {} if args.stats else None
    if args.plan is not None:
        from .review_plan import review_rules, context_json, context_pages
        report = review_rules(pair.before if args.base is not None else None, pair.after, current,
                              plan=plan, before_records=earlier, include_values=args.include_values, after_changes=args.after_changes,
                              max_records=args.max_records, explain_differences=args.explain_differences,
                              pair_by_context=args.pair_by_context, pair_by_anchor=args.pair_by_anchor, fragment_context=args.fragment_context, stats=stats, java_index=args.java_index,
                              incremental_syntax=args.incremental_syntax, pending_only=args.format!="report")
    else:
        report = review(pair.before if args.base is not None else None, pair.after,
                        current, facts=args.facts, contract=contract, before_records=earlier, after_changes=args.after_changes,
                        captures=captures, whole_match=args.match, include_values=args.include_values,
                        max_records=args.max_records, align_text_parameters=args.align_text_parameters,
                        align_text_origins=args.align_text_origins,
                        align_boolean_inputs=args.align_boolean_inputs, align_observations=args.align_observations,
                        explain_differences=args.explain_differences, pair_by_context=args.pair_by_context, pair_by_anchor=args.pair_by_anchor, fragment_context=args.fragment_context,
                        cache_dir=args.cache_dir, stats=stats, java_index=args.java_index,
                        incremental_syntax=args.incremental_syntax, pending_only=args.format != "report")
    report.update(base=pair.base_id, head=pair.head_id)
    if receipt is not None:
        report["scanReceipt"] = receipt
    scope = {"queue": args.queue} if args.queue else {}
    if args.explain_origins:
        scope["explain_origins"] = True
    if args.format == "context":
        _write_output(context_json(report, max_bytes=args.context_bytes, **scope))
    elif args.format == "context-pages":
        pages = context_pages(report, max_bytes=args.context_bytes, **scope)
        if args.spool_pages:
            _write_pages(pages)
        else:
            # Finish validation before writing any bytes. No second joined copy.
            for page in list(pages):
                _write_output(page)
    else:
        _write_output(_encode_report(report, args.max_report_bytes))
    if stats is not None:
        print(json.dumps(stats, separators=(",", ":")), file=sys.stderr)
    return 0


def _write_pages(pages) -> None:
    # context_pages always yields at least the summary. A single page needs
    # no extra buffer. Never emit a prefix if later page validation fails.
    first = next(pages)
    second = next(pages, None)
    if second is None:
        _write_output(first)
        return
    with tempfile.SpooledTemporaryFile(max_size=256 * 1024) as spool:
        spool.write(first)
        spool.write(second)
        del first, second
        for page in pages:
            spool.write(page)
        spool.seek(0)
        for line in spool:
            _write_output(line)


def _write_output(output: bytes) -> None:
    # Keep the size contract on Windows too, where text mode may translate LF.
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(output)
    else:
        sys.stdout.write(output.decode("utf-8"))
