"""Bounded JSON path lists for review --files-from."""
import json
import re

from .git_snapshot import validate_path

MAX_BYTES = 2 * 1024 * 1024
_SPACE = re.compile(r"[ \t\r\n]*")
_FORMAT = "--files-from expects a non-empty JSON array of path strings"


def decode(data: bytes, max_files: int) -> list[str]:
    """Read only string tokens, without building arbitrary JSON containers."""
    if len(data) > MAX_BYTES:
        raise ValueError("--files-from exceeds 2 MiB")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("--files-from requires UTF-8") from None

    decoder = json.JSONDecoder()
    paths: dict[str, None] = {}
    pos = _SPACE.match(text).end()
    if not text.startswith("[", pos):
        raise ValueError(_FORMAT)
    while True:
        pos = _SPACE.match(text, pos + 1).end()
        if not text.startswith('"', pos):
            raise ValueError(_FORMAT)
        if len(paths) >= max_files:
            raise ValueError("--files-from exceeds --max-files")
        try:
            path, end = decoder.raw_decode(text, pos)
        except json.JSONDecodeError:
            raise ValueError(_FORMAT) from None
        try:
            validate_path(path)
        except ValueError:
            raise ValueError(f"--files-from entry {len(paths) + 1} is not a valid repository path") from None
        if path in paths:
            raise ValueError(f"--files-from entry {len(paths) + 1} repeats a path")
        paths[path] = None
        pos = _SPACE.match(text, end).end()
        if text.startswith("]", pos) and _SPACE.match(text, pos + 1).end() == len(text):
            return list(paths)
        if not text.startswith(",", pos):
            raise ValueError(_FORMAT)
