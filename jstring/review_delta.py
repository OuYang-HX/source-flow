"""Complete a changed-files scan from earlier syntax hits, never from earlier answers."""
from __future__ import annotations

import os
from .git_snapshot import validate_path


def changed_sources(before, after):
    """Rescan edited paths, new paths and headers whose language context changed."""
    if before is None or after is None:
        raise ValueError("changed-file records require two source snapshots")
    for src in (before, after):
        for path, data in src.items():
            validate_path(path)
            if type(data) is not bytes:
                raise ValueError("review sources must be bytes")
    scan = {path: data for path, data in after.items() if before.get(path) != data}
    headers = [p for p in after if p.lower().endswith(".h") and p not in scan]
    if headers:
        from .engine import Evaluator
        from .languages import _detect_file

        def native(src):
            result = {}
            for name, contents in src.items():
                try:
                    language = _detect_file(name)
                except ValueError:
                    continue
                if language in ("c", "cpp", None):
                    result[name] = contents
            return result

        base = Evaluator(native(before))
        head = base.updated(native(after))
        for path in headers:
            if (not base.language_of(path) or base.language_of(path) != head.language_of(path)
                    or base.source_error(path) != head.source_error(path)):
                scan[path] = after[path]
    return scan


def _file(record):
    value = record.get("file") if isinstance(record, dict) else None
    if not isinstance(value, str):
        raise ValueError("missing record file")
    return validate_path(value.replace(os.sep, "/").removeprefix("./"))


def complete(before, after, earlier, current, limit):
    """Read once under the usual paired limit, counting both uses of a copied hit."""
    if earlier is None or current is None:
        raise ValueError("changed-file records require full baseline records and changed head records")
    files = changed_sources(before, after)
    old, added, reused = [], [], []
    for row in earlier:
        if len(old) + len(reused) >= limit:
            raise ValueError("record limit exceeded including reused records")
        file = _file(row)
        if file not in before:
            raise ValueError("baseline record outside the selected baseline")
        old.append(row)
        if file in after and file not in files:
            if len(old) + len(reused) >= limit:
                raise ValueError("record limit exceeded including reused records")
            reused.append(row)
    remaining = limit - len(old) - len(reused)
    for row in current:
        if len(added) >= remaining:
            raise ValueError("record limit exceeded including reused records")
        if _file(row) not in files:
            raise ValueError("expected head records only from changed or added files")
        added.append(row)
    summary = dict(baseRecords=len(old), changedRecords=len(added), reusedRecords=len(reused),
                   headRecords=len(added)+len(reused), changedFiles=len(files))
    # Both consumers still validate all selected spans against their own
    # snapshot. There is no projection of a record inside an edited file.
    return old, added + reused, summary


def checked(summary):
    keys = ("baseRecords", "changedRecords", "reusedRecords", "headRecords", "changedFiles")
    if (type(summary) is not dict or set(summary) != set(keys)
            or any(type(summary[k]) is not int or summary[k] < 0 for k in keys)
            or summary["headRecords"] != summary["changedRecords"] + summary["reusedRecords"]
            or summary["baseRecords"] < summary["reusedRecords"]
            or not summary["changedFiles"] and summary["changedRecords"]):
        raise ValueError("invalid changed-file record summary")
    return {k:summary[k] for k in keys}


def scope(pair):
    targets = changed_sources(pair.before, pair.after)
    return dict(schemaVersion=1, base=pair.base_id, head=pair.head_id,
                scan=sorted(targets), reuse=sorted(pair.after.keys()-targets.keys()),
                removed=sorted(pair.before.keys()-pair.after.keys()))


def add_scope(commands):
    from pathlib import Path
    cmd = commands.add_parser("review-scope", help="plan head scans and reuse of same-rule baseline matches")
    cmd.set_defaults(run=_run)
    cmd.add_argument("--repo", type=Path, default=Path("."), help="local Git repository")
    cmd.add_argument("--base", required=True, help="baseline commit")
    cmd.add_argument("--head", default="HEAD", help="head commit")
    cmd.add_argument("--max-files", type=int, default=256)
    cmd.add_argument("--max-bytes", type=int, default=8 * 1024**2, help="combined source bytes")
    cmd.add_argument("--git-timeout", type=float, default=10.0)
    cmd.add_argument("--files-from", metavar="FILE", type=Path, help="JSON array of selected paths")
    cmd.add_argument("--scan-only", action="store_true", help="output the head scan list as a JSON array")
    cmd.add_argument("files", nargs="*", metavar="FILE", help="source paths relative to the Git root")


def _run(args):
    import json
    from .git_snapshot import read_pair
    from .review_cli import _write_output
    from .review_files import MAX_BYTES, decode
    files = args.files
    if args.files_from is not None:
        if files or str(args.files_from) == "-":
            raise ValueError("use a path list file or positional paths")
        with args.files_from.open("rb") as stream:
            files = decode(stream.read(MAX_BYTES+1), args.max_files)
    if not files:
        raise ValueError("select at least one source path or use --files-from")
    pair = read_pair(args.repo, args.base, args.head, files, max_files=args.max_files,
                     max_bytes=args.max_bytes, timeout=args.git_timeout)
    result = scope(pair)
    if args.scan_only:
        result = result["scan"]
    _write_output(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")+b"\n")
    return 0
