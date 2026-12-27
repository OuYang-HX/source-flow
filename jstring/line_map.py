"""Conservative byte offsets between two source snapshots, without a full diff."""
from __future__ import annotations

from bisect import bisect_right
from operator import attrgetter
from typing import NamedTuple


class _Span(NamedTuple):
    start: int
    end: int
    shift: int


def _line_count(data: bytes) -> int:
    return data.count(b"\n") + int(bool(data) and not data.endswith(b"\n"))


def _anchors(data: bytes) -> dict[bytes, tuple[int, int] | None]:
    """Unique nonempty line bodies and their ranges including line endings."""
    unique = {}
    start = 0
    for line in data.split(b"\n"):
        end = start + len(line)
        if end < len(data):
            line = line.removesuffix(b"\r")
            end += 1
        if line:
            unique[line] = None if line in unique else (start, end)
        start = end
    return unique


def _spans(old: bytes, new: bytes) -> list[_Span]:
    spans = []
    targets = _anchors(new)
    # Dict insertion order keeps the source ranges sorted even for moved blocks.
    for body, source in _anchors(old).items():
        target = targets.get(body)
        if source is None or target is None:
            continue
        start, end = source
        other, stop = target
        shift = other - start
        if end - start != stop - other:
            # LF, CRLF or no final newline. Only the body is byte-identical.
            end = start + len(body)
        # Allow repeated lines only inside a byte-identical gap bounded by
        # two unique anchors. These gap comparisons are disjoint in old.
        if spans and spans[-1].shift == shift:
            gap = spans[-1].end
            if old[gap:start] == new[gap + shift:other]:
                start = spans.pop().start
        spans.append(_Span(start, end, shift))
    # Treat the file boundaries as outer anchors only when a verified
    # unique inner line exists. Repeated trailing braces are common in PRs.
    if spans:
        first = spans[0]
        if not first.shift and old[:first.start] == new[:first.start]:
            spans[0] = _Span(0, first.end, 0)
        last = spans[-1]
        if (len(old) + last.shift == len(new)
                and old[last.end:] == new[last.end + last.shift:]):
            spans[-1] = _Span(last.start, len(old), last.shift)
    return spans


def _map(spans: list[_Span], start: int, end: int) -> tuple[int, int] | None:
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        return None
    index = bisect_right(spans, start, key=attrgetter("start")) - 1
    if index < 0 or end > spans[index].end:
        return None
    shift = spans[index].shift
    return start + shift, end + shift


class LineMap:
    """Map nonempty, half-open byte ranges within verified unchanged spans.

    Bound construction by the number of lines per version. Identical snapshots
    need no line index. Missing or ambiguous mappings always return None.
    """

    def __init__(self, old: bytes, new: bytes, *, max_lines: int = 50_000):
        if type(max_lines) is not int or max_lines < 1:
            raise ValueError("max_lines must be a positive integer")
        self.limited = False
        if old == new:
            self._old = self._new = [_Span(0, len(old), 0)]
        elif _line_count(old) > max_lines or _line_count(new) > max_lines:
            self.limited = True
            self._old = self._new = []
        else:
            self._old = _spans(old, new)
            self._new = sorted(_Span(s.start + s.shift, s.end + s.shift, -s.shift)
                               for s in self._old)

    def map_old(self, start: int, end: int) -> tuple[int, int] | None:
        """Translate an old byte range to new coordinates."""
        return _map(self._old, start, end)

    def map_new(self, start: int, end: int) -> tuple[int, int] | None:
        """Translate a new byte range to old coordinates."""
        return _map(self._new, start, end)
