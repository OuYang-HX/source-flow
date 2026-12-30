"""Bounded NDJSON adapter for explicit, byte-selected inspection requests."""

import io
import json
import os
import sys
from pathlib import Path

from . import contracts
from .cli import _local_paths, _source_names
from .decisions import Decision, Reason, Request
from .inspection import Inspector
from .records import _batches

_LIMIT = 128 * 1024
_REQUIRED = {"file", "start", "end", "fact"}
_ALLOWED = _REQUIRED | {"contract", "text"}


def _lines(stream):
    """Reserve two bytes for CRLF. Drain oversized records without joining chunks."""
    while part := stream.readline(_LIMIT + 2):
        lf = "\n" if isinstance(part, str) else b"\n"
        if len(part) > _LIMIT and not part.endswith(lf):
            while part and not part.endswith(lf):
                part = stream.readline(_LIMIT + 2)
            yield None
            continue
        if isinstance(part, str):
            part = part.encode("utf-8", "surrogatepass")
        if part.endswith(b"\n"):
            part = part[:-1].removesuffix(b"\r")
        yield part if len(part) <= _LIMIT else None


def _reject(token):
    raise ValueError("expected integers")


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def _contract(text):
    """Recover the original value slice so whitespace and escapes count toward 64 KiB.

    The whole object has already been decoded and checked for duplicate keys.
    """
    decoder = json.JSONDecoder()
    cursor = text.index("{") + 1
    while True:
        key, end = decoder.raw_decode(text, text.index('"', cursor))
        start = text.index(":", end) + 1
        while text[start] in " \t\r\n":
            start += 1
        _, cursor = decoder.raw_decode(text, start)
        if key == "contract":
            return contracts.parse(text[start:cursor])


def _invalid(message):
    return Decision(Reason.INVALID_INPUT, diagnostics=(message,))


def _request(raw, sources) -> Request | Decision:
    if raw is None:
        return _invalid("line exceeds 128 KiB")
    try:
        text = raw.decode("utf-8")
        obj = json.loads(text, object_pairs_hook=_unique, parse_constant=_reject, parse_float=_reject)
        if type(obj) is not dict or not _REQUIRED <= obj.keys() <= _ALLOWED:
            return _invalid("expected file, start, end and fact with optional text and contract")
        # The JSON decoder accepts escaped unpaired surrogates even in nested keys.
        json.dumps(obj, ensure_ascii=False).encode("utf-8")
        file, start, end, fact = (obj[k] for k in ("file", "start", "end", "fact"))
        if (type(file) is not str or not file or "\0" in file or type(fact) is not str
                or type(start) is not int or type(end) is not int):
            return _invalid("expected string file and fact with integer offsets")
        path = os.path.abspath(file)
        if path not in sources:
            return _invalid("source not provided")
        if not 0 <= start < end <= len(sources[path]):
            return _invalid("invalid byte selection")
        if "text" in obj and (type(obj["text"]) is not str
                              or obj["text"].encode() != sources[path][start:end]):
            return _invalid("text differs from selected source")
    except (ValueError, RecursionError, OSError, OverflowError):
        return _invalid("invalid UTF-8 JSON request")
    try:
        contract = _contract(text) if "contract" in obj else None
    except (ValueError, RecursionError, OSError, OverflowError):
        return _invalid("invalid contract or contract exceeds 64 KiB")
    return Request(path, start, end, fact, contract)


def run(args, parser):
    if not 1 <= args.window <= 2048:
        parser.error("--window requires an integer from 1 to 2048")
    try:
        sources = {}
        for name in args.files:
            path = os.path.abspath(name)
            if path not in sources:
                sources[path] = Path(name).read_bytes()
    except (ValueError, OSError) as exc:
        parser.error(str(exc))

    languages = {path: args.lang for path in sources} if args.lang else None
    view = Inspector(sources, languages=languages, java_index=args.java_index)
    names = _source_names(sources)
    incoming = getattr(sys.stdin, "buffer", sys.stdin)
    output = getattr(sys.stdout, "buffer", sys.stdout)
    rows = enumerate((_request(raw, sources) for raw in _lines(incoming)), 1)
    for view, batch in _batches(rows, view, args.window):
        requests = [item for _, item in batch if isinstance(item, Request)]
        answers = view.decide_many(requests) if requests else []
        if len(answers) != len(requests):
            raise RuntimeError("unexpected decision count")
        decisions = iter(answers)
        for number, item in batch:
            decision = next(decisions) if isinstance(item, Request) else item
            result = _local_paths(decision.to_dict(), names)
            line = json.dumps({"line": number, "decision": result}, ensure_ascii=False, allow_nan=False)
            data = (line + "\n").encode("utf-8", "backslashreplace")
            output.write(data.decode() if isinstance(output, io.TextIOBase) else data)
    return 0
