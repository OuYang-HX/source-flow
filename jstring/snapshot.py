"""Shared helpers for resolving explicitly supplied source snapshots."""
from __future__ import annotations

import os.path
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable

from .decision_errors import require_individual
from .model import Value, unknown


class Paths:
    """Lexical path lookup only. Never consult the filesystem or module loaders."""

    def __init__(self, files: Iterable[str]):
        self._paths: dict[str, list[str]] = defaultdict(list)
        by_dir = defaultdict(list)
        for key in files:
            path = os.path.normpath(key)
            self._paths[path].append(key)
            by_dir[os.path.dirname(path)].append(key)
        self._siblings = {folder: tuple(names) for folder, names in by_dir.items()}

    def siblings(self, file: str) -> tuple[str, ...]:
        return self._siblings.get(os.path.dirname(os.path.normpath(file)), ())

    def relative(self, file: str, candidate: str) -> str | None:
        return self.select(file, (candidate,))

    def select(self, file: str, candidates: Iterable[str]) -> str | None:
        """Resolve only a unique candidate, including duplicates after normalization."""
        base = os.path.dirname(file)
        matches = set()
        for candidate in candidates:
            if not candidate or os.path.isabs(candidate) or "\0" in candidate:
                continue
            path = os.path.normpath(os.path.join(base, candidate))
            matches.update(self._paths.get(path, ()))
            if len(matches) > 1:
                return None
        return next(iter(matches), None)


class Memo:
    """Per-snapshot bounded memoization. Include the declaration and actuals in keys."""

    def __init__(self):
        self._values: dict[Hashable, Value] = {}
        self._active: set[Hashable] = set()
        self._work = 0

    def resolve(self, key: Hashable, compute: Callable[[], Value], *,
                cache_key: Hashable | None = None) -> Value:
        require_individual()
        # Recursion depends on semantic values, but cached explanations must
        # also distinguish two call sites passing equal values.
        stored = key if cache_key is None else cache_key
        if not self._active:
            self._work = 0
        self._work += 1
        if self._work > 4096:
            return unknown("definition work limit exceeded")
        if key in self._active:
            return unknown("cyclic definition")
        if stored in self._values:
            return self._values[stored]
        if len(self._active) >= 40:
            return unknown("definition depth limit exceeded")
        self._active.add(key)
        try:
            value = compute()
        finally:
            self._active.remove(key)
        if value.reason is None and len(self._values) < 1024:
            self._values[stored] = value
        return value
