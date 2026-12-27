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
    if not 0 <= start < end <= len(source) or source[start:end] != text.encode("utf-8"):
        return None
    return start, end


def _query(
    row: dict, captures: str | dict[str, str], source: bytes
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
        capture = single[label if label in single else label.removeprefix("$")]
    except (KeyError, TypeError):
        raise ValueError(f"missing single capture {label}") from None
    span = _span(capture, source)
    if span is None:
        raise ValueError("capture range or text does not match source")
    if not match[0] <= span[0] < span[1] <= match[1]:
        raise ValueError("capture outside match")
    return label.removeprefix("$"), match, (*span, capture["text"])
