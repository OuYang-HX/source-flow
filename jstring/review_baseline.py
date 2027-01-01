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

    __slots__ = ("_sources", "_template", "_inventory", "_records_only")

    def __init__(self, before: Mapping[str, bytes], *, java_index: str = "syntax",
                 incremental_syntax: bool = False, records_only: bool = False):
        if type(records_only) is not bool:
            raise ValueError("expected a boolean records_only policy")
        self._records_only = records_only
        self._sources = self._snapshot(before)
        self._template = Evaluator(self._sources, explain=True, java_index=java_index,
                                   incremental_syntax=incremental_syntax)
        self._index({})

    def updated(self, sources: Mapping[str, bytes]) -> PreparedBase:
        """Prepare a complete replacement snapshot with the same parsing policies.

        Omitted paths disappear. Only unchanged syntax and complete unit
        inventories can be shared. The original remains usable independently.
        """
        result = object.__new__(PreparedBase)
        result._records_only = self._records_only
        result._sources = self._snapshot(sources, self._sources)
        result._template = self._template.updated(result._sources)
        result._index(self._inventory)
        return result

    @staticmethod
    def _snapshot(before, previous=None):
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
            # Keep the same immutable bytes as the shared tree even when a
            # caller reads an identical file into a fresh buffer each time.
            old = previous.get(path) if previous is not None else None
            sources[path] = old if old == data else data
        return sources

    def _index(self, previous):
        self._inventory = {}
        if self._records_only:
            return
        budget = _MAX_UNITS
        for path, data in self._sources.items():
            if not budget:
                return
            root = self._template.root_of(path)
            if root is None or not data:
                continue
            # Both templates are alive here. Root identity also accounts for
            # a change in inferred header language with identical bytes.
            known = previous.get(id(root))
            if known is not None:
                if len(known) > budget:
                    return
                self._inventory[id(root)] = known
                budget -= len(known)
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

    def _compatible(self, java_index, incremental_syntax):
        template = self._template
        return (type(incremental_syntax) is bool and incremental_syntax == template.incremental_syntax
                and type(java_index) is str and java_index == template.java_index)

    def _matches(self, after, java_index, incremental_syntax):
        if not self._compatible(java_index, incremental_syntax):
            return set()
        # Candidate paths only. updated checks language again in the new
        # include context, so identical .h bytes alone never authorize reuse.
        return {path for path, data in after.items()
                if type(path) is str and type(data) is bytes and self._sources.get(path) == data
                and self._template.root_of(path) is not None}

    def _open(self, before, java_index, incremental_syntax, need_units):
        if (not self._compatible(java_index, incremental_syntax)
                or len(before) != len(self._sources)
                or any(type(path) is not str or type(data) is not bytes
                       or self._sources.get(path) != data for path, data in before.items())):
            return None, None
        return self._fork(before, need_units)

    def _fork(self, sources, need_units, *, base=None):
        # Never evaluate the template. updated reconstructs language inference,
        # project indexes and trace state, sharing only unchanged syntax.
        # Sharing an unchanged base root also lets the unit-level reuse checks
        # recognize its identity when other files come from the prepared head.
        snapshot = (self._template.updated(sources) if base is None
                    else base._updated(sources, None, self._template))
        return snapshot, self._inventory.copy() if need_units else None
