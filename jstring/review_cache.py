"""Opt-in, bounded local cache for complete, value-free function facts.

One atomic file holds results for at most the last pair of exact snapshots.
Cache keys include *all* supplied sources, including non-selected declarations.
The in-memory incremental path can additionally reuse units across an edit.
"""
from __future__ import annotations

import json
import os
import stat
import tempfile
from functools import lru_cache
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from . import __version__
from .languages import grammar
from .structure import syntax

_SCHEMA = 1  # Bump when the semantics of any cached fact change.
_FILE = "source-flow-review-v1.json"
_LIMIT = 2 * 1024 * 1024
_ENTRY = 32 * 1024
_GRAPH = "blocks edges complexity selectedBlock reachable branches"
_FIELDS = {
    "aliases": "point selectedBlock selected variables objects pairs mutations effects calls callSites",
    "control": _GRAPH,
    "dominance": _GRAPH + " selectedBlocks immediateDominators immediatePostDominators canReachExit controlDependencies",
    "calls": "basis sites callCount referenceCount references",
    "flow": "variables blocks",
    "symbols": "symbols",
    "ir": "selectedBlocks instructions edges slots",
    "reaching": "selectedBlocks definitions uses selectedDefinitions selectedUses reachingDefinitions reachedUses",
    "parameters": "parameterCount valueParameters conditionParameters unusedParameters calls",
}
_SHAPES = {key: frozenset(fields.split()) | {"complete", "reasons"} for key, fields in _FIELDS.items()}
_SUPPORTED = _SHAPES.keys() | {"syntax", "interproc"}
_NAMED = {"symbols": "symbols", "flow": "variables", "aliases": "variables"}
_NON_LISTS = {"complete": bool, "point": str, "selectedBlock": int, "selected": type(None),
              "effects": dict, "complexity": int, "reachable": bool, "basis": str,
              "callCount": int, "referenceCount": int, "parameterCount": int}


@lru_cache(maxsize=32)
def _version(package):
    try:
        return version(package)
    except PackageNotFoundError:
        return "source"


def _snapshot(ev, sources, options):
    languages = sorted({ev.language_of(f) for f in sources})
    parsers = []
    for lang in languages:
        package = "tree-sitter-" + ("typescript" if lang == "tsx" else lang)
        parser = grammar(lang)
        parsers.append((lang, _version(package), parser.abi_version, parser.semantic_version))
    # Length framing keeps boundaries unambiguous even for unusual paths.
    key = sha256(json.dumps([_SCHEMA, __version__, _version("tree-sitter"),
                             parsers, options, ev.java_index]).encode())
    if "c" in languages:
        key.update(b"c-enumerator-bindings-v2")
    for file, data in sources.items():
        if ev.language_of(file) == "java" and b"\r" in data and data.count(b"\r") != data.count(b"\r\n"):
            key.update(b"java-line-terminators-v2")
        key.update(json.dumps([file, ev.language_of(file), len(data)]).encode())
        key.update(data)
    return key.hexdigest()


def _valid(key, part):
    if key in {"syntax", "interproc"}:
        return part is None
    if (not isinstance(part, dict) or part.keys() != _SHAPES[key] or
            part["complete"] is not True or part["reasons"] != []):
        return False
    for field in ("sites", "references", "calls", "callSites"):
        if field in part and part[field] != []:
            return False
    if any(type(value) is not _NON_LISTS.get(field, list) for field, value in part.items()):
        return False
    if key == "aliases" and any(not isinstance(pair, dict) or pair.get("relation") not in ("must", "may")
                                for pair in part["pairs"]):
        return False
    if key == "parameters":
        count = part["parameterCount"]
        if not 0 <= count <= 64:
            return False
        for field in ("valueParameters", "conditionParameters", "unusedParameters"):
            values = part[field]
            if len(values) > count or not all(type(i) is int and 0 <= i < count for i in values):
                return False
    return True


def _pack(site, source):
    # Only the explicitly enumerated fact shapes below have no literal fields.
    # Never persist arbitrary dictionaries, unresolved diagnostics or file paths.
    result = {}
    for key, data in site.facts.items():
        if (not data["complete"] or data["reasons"] or data.get("calls") or data.get("sites")
                or data.get("references") or data.get("value") or data.get("callSites")):
            return None
        if key == "syntax":
            # Rebuild cheap syntax (including its declaration name) on a hit.
            data = None
        elif key == "interproc":
            if data.get("value") != [] or data.get("kind") != "call-sites":
                return None
            data = None
        elif key in _NAMED:
            field = _NAMED[key]
            entries = []
            for entry in data[field]:
                span = entry["declaration"]["byteOffset"]
                if source[span["start"]:span["end"]] != entry["name"].encode():
                    return None  # Normalized or escaped identifier.
                entries.append(dict(entry, name=None))
            data = dict(data, **{field: entries})
        if not _valid(key, data):
            return None
        result[key] = data
    return result


def _restore(site, ev, data, facts):
    if not isinstance(data, dict) or tuple(data) != facts:
        return None
    for key, part in data.items():
        if not _valid(key, part):
            return None
        if key == "syntax":
            data[key] = syntax(site.node, site.node, ev.language_of(site.file))
        elif key == "interproc":
            data[key] = dict(complete=True, reasons=[], kind="call-sites", calls=[], sites=[], value=[])
        elif key in _NAMED:
            for entry in part[_NAMED[key]]:
                if not isinstance(entry, dict) or entry["name"] is not None:
                    return None
                span = entry["declaration"]["byteOffset"]
                start, end = span["start"], span["end"]
                if not site.span[0] <= start < end <= site.span[1] or end - start > 256:
                    return None
                ident = ev.exact_node(site.file, start, end)
                if not ident or ident.type != "identifier":
                    return None
                entry["name"] = ident.text.decode()
    return data


def _read(path):
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > _LIMIT:
            return {}
        with os.fdopen(os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)), "rb") as stream:
            raw = stream.read(_LIMIT + 1)
        if len(raw) <= _LIMIT:
            envelope = json.loads(raw)
            if isinstance(envelope, dict) and envelope.get("schema") == _SCHEMA:
                rows = envelope.get("entries")
                if isinstance(rows, dict) and len(rows) <= 2048:
                    encoded = json.dumps(rows, separators=(",", ":"), allow_nan=False).encode()
                    if sha256(encoded).hexdigest() == envelope.get("checksum"):
                        return rows
    except (OSError, ValueError, RecursionError):
        pass
    return {}


class ReviewCache:
    def __init__(self, directory: Path, facts, include_values, max_records):
        self.path = Path(directory) / _FILE
        self.facts = facts
        self.options = facts, include_values, max_records
        self.hits = self.misses = self.writes = 0
        self.pending = {}
        self.enabled = set(facts) <= _SUPPORTED and max_records <= 2048
        self.entries = None

    def load(self, ev, sources, sites):
        if not self.enabled or not sites or any(ev.source_error(f) for f in sources):
            return
        if self.entries is None:
            try:
                if self.path.parent.is_symlink() or self.path.is_symlink():
                    self.enabled = False
                    return
                self.entries = _read(self.path)
            except OSError:
                self.enabled = False
                return
        snapshot = _snapshot(ev, sources, self.options)
        for i, site in enumerate(sites):
            if site.rule != "function":
                continue
            key = f"{snapshot}.{i}"
            self.pending[key] = site, sources[site.file]
            if site.facts is not None:
                continue
            if key in self.entries:
                try:
                    site.facts = _restore(site, ev, self.entries[key], self.facts)
                except (KeyError, TypeError, ValueError, IndexError):
                    site.facts = None
            if site.facts is None:
                self.misses += 1
            else:
                self.hits += 1

    def save(self):
        if not self.pending or not self.misses:
            return
        rows = bytearray(b"{")
        count = 0
        for key, (site, source) in self.pending.items():
            data = _pack(site, source)
            if data is None:
                continue
            row = json.dumps({key: data}, separators=(",", ":")).encode()[1:-1]
            if len(row) > _ENTRY:
                continue
            if len(rows) + len(row) + 128 > _LIMIT:
                break
            if count:
                rows.extend(b",")
            rows.extend(row)
            count += 1
        if not count:
            return
        rows.extend(b"}")
        tmp = None
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if self.path.parent.is_symlink() or self.path.is_symlink():
                return
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as stream:
                tmp = Path(stream.name)
                stream.write(json.dumps({"schema": _SCHEMA, "checksum": sha256(rows).hexdigest()}).encode()[:-1])
                stream.write(b',"entries":')
                stream.write(rows)
                stream.write(b"}")
            os.replace(tmp, self.path)
            self.writes = count
        except OSError:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass  # A read-only cache must never affect the review.
