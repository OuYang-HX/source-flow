"""A snapshot of explicitly supplied UTF-8 files and byte-addressed queries."""
from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from functools import cached_property

from tree_sitter import Node, Parser, Tree

from . import languages as registry
from .decision_errors import require_individual
from .java import Java
from .symbols import Symbols
from .model import Value, unknown
from .proof import Evidence, collecting

_UNICODE_ESCAPE = re.compile(rb"\\u+[0-9a-fA-F]{4}")
_LONE_CR = re.compile(rb"\r(?!\n)")
_UNRESOLVED = unknown("unresolved expression")
JAVA_INDEXES = ("syntax", "declarations")
_STRINGS = {
    "string_literal", "string", "template_string", "raw_string_literal",
    "interpreted_string_literal", "concatenated_string", "literal",
}
_EXPRESSION_TYPES = _STRINGS | {
    "identifier", "field_access", "method_invocation", "binary_expression",
    "parenthesized_expression", "ternary_expression", "binary_operator",
    "conditional_expression", "case", "if_expression", "call", "call_expression",
    "invocation", "field", "member_expression", "attribute", "scoped_identifier",
    "subscript", "subscript_expression",
}


def _line_data(data: bytes, lang: str) -> bytes:
    # JLS 3.4 and Python lexical analysis 2.1.2 both count a lone CR as
    # a physical line ending. Otherwise a comment may hide the next write.
    # Preserve the length, original CRLF pairs and original capture bytes.
    return _LONE_CR.sub(b"\n", data) if lang in {"java", "python"} and b"\r" in data else data


class Evaluator:
    """Parse each file once per snapshot. Optional overrides are keyed by filename."""

    def __init__(self, sources: Mapping[str, str | bytes], *, languages: Mapping[str, str] | None = None,
                 explain: bool = False, java_index: str = "syntax", incremental_syntax: bool = False):
        if type(incremental_syntax) is not bool:
            raise ValueError("expected a boolean incremental_syntax policy")
        self._incremental_syntax = incremental_syntax
        if not isinstance(java_index, str) or java_index not in JAVA_INDEXES:
            raise ValueError("expected java_index to be syntax or declarations")
        self._java_index = java_index
        self._init_snapshot(sources, languages, explain, None)

    def updated(self, sources: Mapping[str, str | bytes], *,
                languages: Mapping[str, str] | None = None) -> Evaluator:
        """Build a new snapshot from a complete source map, retaining explain mode.

        Omitting a file removes it. Supply any language overrides again, just as
        for a fresh Evaluator. Unchanged files can share their roots. With
        incremental_syntax enabled a local edit may reparse a copy of the old
        tree. Header inference, indexes and answers belong to the new snapshot.
        """
        return self._updated(sources, languages)

    def _updated(self, sources, languages, alternate: Evaluator | None = None):
        """Prefer this snapshot's unchanged roots, then any exact prepared roots."""
        snapshot = object.__new__(Evaluator)
        snapshot._java_index = self._java_index
        snapshot._incremental_syntax = self._incremental_syntax
        snapshot._init_snapshot(sources, languages, self.explain, self, alternate)
        return snapshot

    def _init_snapshot(self, sources: Mapping[str, str | bytes], languages: Mapping[str, str] | None,
                       explain: bool, previous: Evaluator | None, alternate: Evaluator | None = None):
        self._data: dict[str, bytes] = {}
        self._roots: dict[str, Node] = {}
        self._trees: dict[str, Tree] | None = {} if self._incremental_syntax else None
        self._edited: set[str] | None = set() if self._incremental_syntax else None
        self._languages: dict[str, str] = {}
        self._errors: dict[str, str] = {}
        self._invalid_sources: set[str] = set()
        self._sql_fragments: dict[str, bytes] = {}
        self._c_bool_files: dict[str, frozenset[str]] = {}
        overrides = dict(languages or {})
        parsers = {}

        def load(file: str, lang: str):
            src = sources[file]
            self._languages[file] = lang
            try:
                data = src.encode("utf-8") if isinstance(src, str) else src
                if not isinstance(data, bytes):
                    raise TypeError("source must be str or bytes")
                # Retain exact source bytes, without retaining the previous snapshot.
                reusable = previous
                if (previous is None or previous._languages.get(file) != lang
                        or previous._data.get(file) != data):
                    reusable = (alternate if alternate is not None and alternate._languages.get(file) == lang
                                and alternate._data.get(file) == data else None)
                if reusable is not None:
                    self._data[file] = reusable._data[file]
                    self._roots[file] = reusable._roots[file]
                    if self._trees is not None:
                        self._trees[file] = reusable._trees[file]
                    return
                data.decode("utf-8")
            except UnicodeError:
                self._invalid_sources.add(file)
                self._errors[file] = "invalid UTF-8"
                return
            # Java rewrites Unicode escapes before tokenization, even inside comments.
            if lang == "java" and _UNICODE_ESCAPE.search(data):
                self._errors[file] = "unsupported Java Unicode escape"
                return
            if lang not in parsers:
                try:
                    parsers[lang] = Parser(registry.grammar(lang))
                except (ImportError, ValueError) as exc:
                    self._errors[file] = f"{lang} parser unavailable: {exc}"
                    return
            source = _line_data(data, lang)
            tree = None
            if (self._trees is not None and previous is not None
                    and previous._languages.get(file) == lang and file in previous._trees):
                from .syntax_edits import reparse
                # Always compute points on the representation given to the parser.
                # Reuse no evidence, symbol binding or unit result for an edited file.
                old = _line_data(previous._data[file], lang)
                tree = reparse(parsers[lang], previous._trees[file], old, source)
                if tree is not None:
                    if tree.root_node.has_error:
                        tree = None
                    else:
                        self._edited.add(file)
            if tree is None:
                tree = parsers[lang].parse(source)
            root = tree.root_node
            if root.has_error:
                self._invalid_sources.add(file)
                self._errors[file] = ("Java" if lang == "java" else lang) + " parse error"
                if lang == "sql" and len(data) <= 32768:
                    # Retain at most 512 KiB for the opt-in projection adapter.
                    # Keep selection deterministic across source map orderings.
                    self._sql_fragments[file] = data
                    if len(self._sql_fragments) > 16:
                        del self._sql_fragments[max(self._sql_fragments)]
                return
            self._roots[file] = root
            if self._trees is not None:
                self._trees[file] = tree
            self._data[file] = data

        headers = []
        for file in sources:
            try:
                lang = registry.canonical(overrides[file]) if file in overrides else registry._detect_file(file)
            except ValueError as exc:
                self._errors[file] = str(exc)
                continue
            if lang is None:
                headers.append(file)
                continue
            load(file, lang)
        if headers:
            ambiguous = registry.header_languages(self._roots, self._languages, headers, load)
            for file in headers:
                if file in ambiguous or file not in self._languages:
                    self._data.pop(file, None)
                    self._roots.pop(file, None)
                    if self._trees is not None:
                        self._trees.pop(file, None)
                        self._edited.discard(file)
                    self._languages.pop(file, None)
                    self._invalid_sources.discard(file)
                    self._errors[file] = "ambiguous .h file: specify c or cpp"
        self._trace_files = {root: file for file, root in self._roots.items()} if explain else None

    @property
    def incremental_syntax(self) -> bool:
        """Allow an updated snapshot to reparse narrow edits using a copied tree."""
        return self._incremental_syntax

    @property
    def incremental_files(self) -> int:
        """Files accepted after passing an edited tree. Excludes identical snapshots."""
        return len(self._edited) if self._edited is not None else 0

    @property
    def java_index(self) -> str:
        """Budget for Java direct calls. Other language groups keep their own limits."""
        return self._java_index

    @cached_property
    def _project(self):
        # Registry grouping is only needed by non-Java value adapters.
        # Updated snapshots may share roots, never this per-file index.
        return registry.Project(self._roots, self._languages)

    @cached_property
    def _java(self):
        # Never transfer symbol indexes across versions, including unchanged files.
        missing = any(self._languages.get(f) == "java" for f in self._errors)
        roots = {f: root for f, root in self._roots.items() if self._languages[f] == "java"}
        return Java(roots, incomplete=missing)

    @property
    def explain(self) -> bool:
        return self._trace_files is not None

    def _complete(self, value: Value) -> Value:
        if self.explain and value._proof is None:
            return Value(value.values, value.reason, Evidence(), value._paths)
        return value

    @property
    def java_symbols(self) -> Symbols:
        """Share this snapshot's declaration index with on-demand analyses."""
        return self._java.symbols

    def files(self) -> tuple[str, ...]:
        """Names in this snapshot, including any failures."""
        return tuple(dict.fromkeys((*self._roots, *self._errors)))

    def root_of(self, file: str) -> Node | None:
        """Read-only syntax root. See source_error for missing roots."""
        return self._roots.get(file)

    def language_of(self, file: str) -> str | None:
        return self._languages.get(file)

    def _c_bool_context(self, file: str, token: str) -> bool:
        """Share the C23 keyword check across local value, state and review."""
        if file not in self._c_bool_files:
            from .predicates import c_bool_context
            self._c_bool_files[file] = c_bool_context(self.root_of(file))
        return token in self._c_bool_files[file]

    def source_error(self, file: str) -> str | None:
        """Return the source loading error, if any, without evaluating queries."""
        return None if file in self._roots else self._errors.get(file, "source not provided")

    def has_exact_node(self, file: str, start: int, end: int) -> bool:
        """Check a named AST node's half-open UTF-8 range in this snapshot."""
        return self.exact_node(file, start, end) is not None

    def exact_node(self, file: str, start: int, end: int) -> Node | None:
        """Locate a named syntax node for a byte-exact, read-only inspection."""
        if (file not in self._roots or type(start) is not int or type(end) is not int
                or not 0 <= start < end <= len(self._data[file])):
            return None
        n = self._roots[file].named_descendant_for_byte_range(start, end)
        return n if n is not None and n.byte_range == (start, end) else None

    def at(self, file: str, start: int, end: int, *, text: str | None = None) -> Value:
        """Evaluate an exact UTF-8 byte range [start, end)."""
        return self.at_many(file, [(start, end, text)])[0]

    def at_many(self, file: str, queries: Iterable[tuple[int, int, str | None]]) -> list[Value]:
        """Group identical nodes and map the values back to the original record order."""
        values = self._batch(file, queries)
        return [self._complete(v) for v in values] if self.explain else values

    def _batch(self, file: str, queries: Iterable[tuple[int, int, str | None]]) -> list[Value]:
        if file not in self._roots:
            return [unknown(self._errors.get(file, "source not provided")) for _ in queries]
        data, root, lang = self._data[file], self._roots[file], self._languages[file]
        results = []
        targets = defaultdict(list)
        for i, (start, end, expected) in enumerate(queries):
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(data):
                results.append(unknown("invalid byte range"))
                continue
            if expected is not None and (not isinstance(expected, str)
                                         or data[start:end] != expected.encode("utf-8", "surrogatepass")):
                results.append(unknown("expression text mismatch"))
                continue
            node = root.named_descendant_for_byte_range(start, end)
            if node is None or (node.start_byte, node.end_byte) != (start, end):
                results.append(unknown("not an exact expression range"))
                continue
            results.append(_UNRESOLVED)
            targets[node].append(i)
        if not targets:
            return results

        try:
            adapter = self._java if lang == "java" else self._project
            # Only the adapter belongs to this snapshot. A caller's query
            # generator can perform its own, unrelated evaluations.
            if self._trace_files is None:
                answers = adapter.evaluate(file, list(targets))
            else:
                with collecting(self._trace_files):
                    answers = adapter.evaluate(file, list(targets))
        except RecursionError:
            require_individual()
            answers = {n: unknown("structure nesting limit exceeded") for n in targets}
        for node, indices in targets.items():
            if node in answers:
                for i in indices:
                    results[i] = answers[node]
        return results

    def at_position(self, file: str, line: int, column: int) -> Value:
        """Select the innermost expression at one-based line and Unicode column."""
        return self._complete(self._at_position(file, line, column))

    def node_at(self, file: str, line: int, column: int) -> Node:
        """Select the smallest named node at a one-based character position."""
        if file not in self._roots:
            raise ValueError(self._errors.get(file, "source not provided"))
        if min(line, column) < 1:
            raise ValueError("invalid source position")
        data = _line_data(self._data[file], self._languages[file])
        start = 0
        for _ in range(line - 1):
            start = data.find(b"\n", start) + 1
            if not start:
                raise ValueError("line out of range")
        end = data.find(b"\n", start)
        row = data[start:None if end < 0 else end].decode().rstrip("\r")
        if column > len(row):
            raise ValueError("column out of range")
        offset = start + len(row[:column - 1].encode())
        n = self._roots[file].named_descendant_for_byte_range(offset, offset + 1)
        if n is None:
            raise ValueError("no syntax node at position")
        return n

    def _at_position(self, file: str, line: int, column: int) -> Value:
        try:
            n = self.node_at(file, line, column)
        except ValueError as exc:
            return unknown(str(exc))
        while n is not None:
            if n.type in _EXPRESSION_TYPES or n.type in {"property_identifier", "field_identifier"}:
                p = n.parent
                if self._languages[file] != "java":
                    # A click on a callee or selected member refers to the full
                    # call/field. A click on its argument stays on that argument.
                    while p is not None and p.type in {
                        "call", "call_expression", "member_expression", "attribute",
                        "field", "scoped_identifier", "selector_expression", "object_reference",
                        "invocation", "qualified_identifier", "subscript", "subscript_expression",
                    }:
                        if p.type == "subscript" and p.child_by_field_name("value") != n:
                            break
                        if p.type == "subscript_expression" and p.child_by_field_name("object") != n:
                            break
                        if (p.type in {"call", "call_expression"} and p.child_by_field_name("function") != n):
                            break
                        if p.type == "invocation" and n.type != "object_reference":
                            break
                        n, p = p, p.parent
                    return self.at(file, n.start_byte, n.end_byte)
                if (n.type == "identifier" and p and
                        (p.child_by_field_name("field") == n or
                         (p.type == "method_invocation" and p.child_by_field_name("name") == n))):
                    n = p
                return self.at(file, n.start_byte, n.end_byte)
            if n.type not in {
                "string_fragment", "escape_sequence", "string_content", "string_start", "string_end",
                "interpreted_string_literal_content", "raw_string_literal_content", "op_other",
            }:
                break
            n = n.parent
        return unknown("no expression at position")
