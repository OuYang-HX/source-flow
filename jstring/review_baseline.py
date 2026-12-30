"""Caller-owned syntax for repeated comparisons against one source snapshot."""
from __future__ import annotations

from collections.abc import Mapping

from .engine import Evaluator
from .git_snapshot import validate_path
from .structure import SyntaxIndexExhausted, units


_MAX_UNITS = 4096


class PreparedBase:
    """Parse a private copy of one baseline for sequential review calls.

    Accepts up to 512 files and 4 MiB of source plus UTF-8 paths. These
    limits bound input, not the native parser's exact memory footprint.
    Keeps at most 4096 unit nodes. Drop the object to release the baseline.
    No head, result, or populated analysis index is retained.
    """

    __slots__ = ("_sources", "_template", "_inventory")

    def __init__(self, before: Mapping[str, bytes], *, java_index: str = "syntax",
                 incremental_syntax: bool = False):
        sources = {}
        remaining = 4 * 1024 * 1024
        for path, data in before.items():
            if type(path) is not str or type(data) is not bytes:
                raise ValueError("prepared sources require plain str paths and bytes")
            if len(sources) >= 512 or len(path) + len(data) > remaining:
                raise ValueError("prepared baseline size limit exceeded")
            validate_path(path)
            remaining -= len(path.encode("utf-8")) + len(data)
            if remaining < 0:
                raise ValueError("prepared baseline size limit exceeded")
            sources[path] = data
        self._sources = sources
        self._template = Evaluator(sources, explain=True, java_index=java_index,
                                   incremental_syntax=incremental_syntax)
        self._inventory = {}
        budget = _MAX_UNITS
        for path, data in sources.items():
            root = self._template.root_of(path)
            if root is None or not data:
                continue
            nodes = []
            try:
                for node in units(root):
                    if not budget:
                        return  # Never cache a partial file.
                    nodes.append(node)
                    budget -= 1
            except SyntaxIndexExhausted:
                # Record mode needs no inventory. Unit mode must apply its
                # normal limits and raise the same error at the same point.
                continue
            self._inventory[id(root)] = tuple(nodes)

    def _open(self, before, java_index, incremental_syntax, need_units):
        template = self._template
        if (type(incremental_syntax) is not bool or incremental_syntax != template.incremental_syntax
                or type(java_index) is not str or java_index != template.java_index
                or len(before) != len(self._sources)
                or any(type(path) is not str or type(data) is not bytes
                       or self._sources.get(path) != data for path, data in before.items())):
            return None, None
        # Never evaluate the template. updated reconstructs language inference,
        # project indexes and trace state, sharing only unchanged syntax.
        return template.updated(before), self._inventory.copy() if need_units else None
