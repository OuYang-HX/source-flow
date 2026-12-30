"""Parse saved ast-grep records without using them as filesystem instructions."""
import json
from collections.abc import Iterator
from pathlib import Path
from typing import TextIO


def _unique_keys(pairs: list) -> dict:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key in JSON object")
    return obj


def _check_bindings(data: dict) -> None:
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object mapping ruleId to capture name")
    for rule, label in data.items():
        if not isinstance(rule, str) or not rule.strip():
            raise ValueError("ruleId must not be empty")
        if not isinstance(label, str) or not label.removeprefix("$").strip():
            raise ValueError(f"capture name for {rule!r} must be a nonempty string")


def _bindings(file: str, *, data_bytes: bytes | None = None) -> dict[str, str]:
    try:
        raw = Path(file).read_bytes() if data_bytes is None else data_bytes
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
        _check_bindings(data)
        return data
    except ValueError as exc:
        raise ValueError(f"invalid --bindings {file}: {exc}") from exc


def _records(stream: TextIO) -> Iterator[dict]:
    first = True
    for number, line in enumerate(stream, 1):
        if not line.strip():
            continue
        if first and line.lstrip().startswith("["):
            yield from json.loads(line + stream.read(), object_pairs_hook=_unique_keys)
            return
        first = False
        try:
            yield json.loads(line, object_pairs_hook=_unique_keys)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON on stdin line {number}: {exc.msg}") from exc


def _span(node: dict, source: bytes) -> tuple[int, int] | None:
    """Require an exact, nonempty UTF-8 byte span in this source version."""
    try:
        offsets = node["range"]["byteOffset"]
        start, end, text = offsets["start"], offsets["end"], node["text"]
    except (KeyError, TypeError):
        return None
    if type(start) is not int or type(end) is not int or not isinstance(text, str):
        return None
    if not 0 <= start < end <= len(source):
        return None
    snippet = text.encode("utf-8")
    if len(snippet) != end - start or not source.startswith(snippet, start, end):
        return None
    return start, end


def _query(
    row: dict, captures: str | dict[str, str], source: bytes, *, unique=False
) -> tuple[str, tuple[int, int], tuple[int, int, str]]:
    if isinstance(captures, dict):
        rule = row.get("ruleId")
        if not isinstance(rule, str) or not rule.strip():
            raise ValueError("missing or invalid ruleId")
        if rule not in captures:
            raise ValueError("no capture binding for ruleId")
        label = captures[rule]
    else:
        label = captures
    match = _span(row, source)
    if match is None:
        raise ValueError("match range or text does not match source")
    try:
        single = row["metaVariables"]["single"]
        # Historical annotations give exact keys precedence. Paired reviews
        # canonicalize labels, so the same label must identify just one site.
        name = label.removeprefix("$")
        if unique and (not isinstance(single, dict) or (name in single and "$" + name in single)):
            raise ValueError(f"missing or ambiguous single capture {label}")
        capture = single[label if label in single else name]
    except (KeyError, TypeError):
        raise ValueError(f"missing single capture {label}") from None
    span = _span(capture, source)
    if span is None:
        raise ValueError("capture range or text does not match source")
    if not match[0] <= span[0] < span[1] <= match[1]:
        raise ValueError("capture outside match")
    return label.removeprefix("$"), match, (*span, capture["text"])


def _verified(row, captures, source, language, *, unique=False):
    """Apply the same byte and language checks to CLI and in-process records."""
    if captures is None:
        match = _span(row, source)
        if match is None:
            raise ValueError("match range or text does not match source")
        query = (*match, row["text"])
    else:
        _, _, query = _query(row, captures, source, unique=unique)
    if "language" in row and language is not None:
        from .languages import canonical
        if canonical(row["language"]) != language:
            raise ValueError("record language differs from source language")
    return query


def _batches(incoming, view, window, *, single=False):
    """Group records without changing the source universe at a boundary."""
    from itertools import islice

    if window is not None and (type(window) is not int or not 1 <= window <= 2048 or view is None):
        raise ValueError("window requires analysis facts and an integer from 1 to 2048")
    size = 1 if single else (32 if view is not None else 1024)
    left = 0
    while batch := list(islice(incoming, min(size, left or window or size))):
        if window is not None:
            if left == 0:
                from .inspection import Inspector
                view = Inspector(view.evaluator, literal_endpoints=view._literal_endpoints)
                left = window
            left -= len(batch)
        yield view, batch


def _annotations(view, records, captures, facts, window=None):
    from collections import defaultdict

    if isinstance(captures, dict):
        _check_bindings(captures)
        captures = dict(captures)
    elif captures is not None and (not isinstance(captures, str) or not captures.removeprefix("$").strip()):
        raise ValueError("expected a capture name or bindings by rule")
    if isinstance(records, (str,bytes,dict)):
        raise ValueError("expected an iterable of matches or a text stream")
    ev = view.evaluator
    source = ev._data
    rows = _records(records) if hasattr(records,"read") else records
    incoming = enumerate(rows,1)
    for view, batch in _batches(incoming, view, window):
        grouped = defaultdict(list)
        output = []
        for number,row in batch:
            if not isinstance(row,dict):
                raise ValueError(f"record {number} must be an object")
            if "analysis" in row:
                raise ValueError(f"record {number} already has a field named analysis")
            report = row.copy()
            output.append(report)
            try:
                key = row.get("file")
                if not isinstance(key,str):
                    raise ValueError("file not provided")
                # Only explicit in-memory names. No filesystem resolution, suffix
                # search, case folding or dependency discovery from a record.
                if key not in source and key not in ev._errors:
                    key = key.replace("\\","/").removeprefix("./")
                if key in ev._errors:
                    raise ValueError(ev.source_error(key))
                if key not in source:
                    raise ValueError("file not provided")
                query = _verified(row,captures,source[key],ev.language_of(key))
                grouped[key].append((report,query[:2]))
            except ValueError as exc:
                report["analysis"] = {"error":str(exc)}
        for key,items in grouped.items():
            results = view.at_many(key,(q for _,q in items),facts=facts)
            for (report,_),answer in zip(items,results,strict=True):
                report["analysis"] = answer
        yield from output
