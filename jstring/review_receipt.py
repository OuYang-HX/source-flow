"""Check a producer's completion declaration against the exact review inputs."""
from __future__ import annotations

import io
import json
import re
from hashlib import sha256

from .git_snapshot import GitPair, validate_path
from .records import _records, _unique_keys


def _side(commit, files, records, rows, rules):
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit):
        raise ValueError("scan receipt requires a full commit ID")
    if not isinstance(rules, str) or not re.fullmatch(r"[0-9a-f]{64}", rules):
        raise ValueError("scan receipt requires a rules SHA-256")
    if not isinstance(records, bytes) or not isinstance(rows, list) or not isinstance(files, dict):
        raise ValueError("scan receipt requires source files and record input")
    digests = {}
    try:
        for path, content in files.items():
            validate_path(path)
            if not isinstance(content, bytes):
                raise ValueError
            content.decode("utf-8")
            digests[path] = sha256(content).hexdigest()
    except ValueError:
        raise ValueError("scan receipt requires canonical paths and UTF-8 sources") from None
    for row in rows:
        path = row.get("file") if isinstance(row, dict) else None
        if not isinstance(path, str) or path not in digests:
            raise ValueError("scan receipt record outside selected files")
    return {"commit": commit, "files": digests, "records": len(rows),
            "recordsSha256": sha256(records).hexdigest(), "rulesSha256": rules,
            "status": "complete"}


def completed_side(commit: str, files: dict[str, bytes], records: bytes, rules_sha256: str) -> dict:
    """Call only after successful scanning of every supplied file with the given rules."""
    if not isinstance(records, bytes):
        raise ValueError("scan receipt requires record bytes")
    try:
        rows = list(_records(io.StringIO(records.decode("utf-8"))))
    except (ValueError, RecursionError):
        raise ValueError("scan receipt requires UTF-8 JSON or NDJSON records") from None
    return _side(commit, files, records, rows, rules_sha256)


def _check(side, commit, files, records, rows):
    if not isinstance(side, dict) or side.get("status") != "complete":
        raise ValueError("scan receipt missing complete side")
    rules = side.get("rulesSha256")
    expected = _side(commit, files, records, rows, rules)
    # JSON true and 1.0 compare equal to the integer 1 in Python.
    if type(side.get("records")) is not int or side != expected:
        raise ValueError("scan receipt does not match review inputs")
    return rules


def validate(data: bytes, pair: GitPair, *, before: bytes | None, after: bytes,
             before_rows: list | None, after_rows: list, after_changes: bool = False) -> dict:
    """Use the same parsed rows as review, in original order before any filtering."""
    if not isinstance(data, bytes):
        raise ValueError("scan receipt requires JSON bytes")
    try:
        receipt = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError):
        raise ValueError("scan receipt requires one UTF-8 JSON object with unique keys") from None
    if (not isinstance(receipt, dict) or set(receipt) != {"schemaVersion", "before", "after"}
            or type(receipt["schemaVersion"]) is not int or receipt["schemaVersion"] != 1):
        raise ValueError("scan receipt requires schema version 1 and both side fields")
    if type(after_changes) is not bool:
        raise ValueError("expected a Boolean changed-files switch")
    sources = pair.after
    if after_changes:
        from .review_delta import changed_sources
        if before is None or before_rows is None or pair.base_id is None:
            raise ValueError("changed-file receipt requires complete baseline records")
        sources = changed_sources(pair.before, pair.after)
    rules = _check(receipt["after"], pair.head_id, sources, after, after_rows)
    if before is None:
        if before_rows is not None or receipt["before"] is not None:
            raise ValueError("scan receipt has unexpected baseline")
    elif _check(receipt["before"], pair.base_id, pair.before, before, before_rows) != rules:
        raise ValueError("scan receipt rules differ between sides")
    return {"schemaVersion": 1, "status": "consistent", "sides": 1 if before is None else 2}
