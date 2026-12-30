"""Narrow adapters for two PostgreSQL SELECT forms missing from the grammar.

Build only a private parse view. Insertions are validated structurally and
never appear in the public snapshot, in returned evidence or in another fact.
"""
from __future__ import annotations

import re

from tree_sitter import Parser

from . import languages
from .decision_errors import Exhausted, Unsupported, is_strict, legacy_failure
from .sql_projection import (_answer, _bind, _kinds, _need, _parts, _tokens,
                             _unresolved, _Unknown, _Budget, _budget, _LIMIT)

_SOURCE = b" FROM _sf_input_ "
_DIRECTION = b" ASC "
_WORD = re.compile(rb"[a-zA-Z_][a-zA-Z_0-9$]*")
_DIGITS = re.compile(rb"[0-9]+")
_SPACE = b" \t\r\n\f"


def _lex(data):
    """Tokenize just enough to identify clause boundaries outside quotes."""
    i = 0
    while i < len(data):
        c = data[i:i+1]
        if c in _SPACE:
            i += 1
            continue
        if data.startswith(b"--", i):
            while i < len(data) and data[i:i+1] not in b"\r\n":
                i += 1
            continue
        if data.startswith(b"/*", i):
            end = data.find(b"*/", i+2)
            _need(end >= 0 and data.find(b"/*", i+2, end) == -1)
            i = end + 2
            continue
        start = i
        if c in (b"'", b'"'):
            i += 1
            while True:
                end = data.find(c, i)
                _need(end >= 0 and data.find(b"\\", i, end) == -1)
                i = end + 1
                if not data.startswith(c, i):
                    break
                i += 1
            word = b"quoted"
        elif match := _WORD.match(data, i) or _DIGITS.match(data, i):
            i = match.end()
            word = match.group().lower()
        else:
            _need(c in b"();,+-*/%.=<>!")
            word = c
            i += 1
        yield start, i, word


def _edits(data, tokens):
    _budget(len(tokens) <= 4096, _LIMIT)
    _need(b"\0" not in data, _LIMIT)
    scopes, edits = [None], []
    for n, (start, _, word) in enumerate(tokens):
        if word == b"(":
            _budget(len(scopes) <= 48, _LIMIT)
            scopes.append(None)
        elif word == b")":
            _need(len(scopes) > 1)
            scopes.pop()
        elif word == b";":
            _need(len(scopes) == 1)
            scopes[0] = None
        elif word == b"select":
            _need(scopes[-1] is None)
            scopes[-1] = b"select"
        elif scopes[-1] and word == b"from":
            scopes[-1] = b"from"
        elif scopes[-1] and n+1 < len(tokens):
            nxt = tokens[n+1][2]
            if word in (b"group", b"order") and nxt == b"by":
                if scopes[-1] == b"select":
                    _need(tokens[n-1][1] < start or tokens[n-1][2] == b")")
                    edits.append((start, _SOURCE))
                scopes[-1] = word
            elif (word == b"nulls" and nxt in (b"first", b"last") and scopes[-1] == b"order"
                  and tokens[n-1][2] not in (b"asc", b"desc")):
                _need(tokens[n-1][1] < start or tokens[n-1][2] == b")")
                edits.append((start, _DIRECTION))
        _budget(len(edits) <= 16, _LIMIT)
    _need(len(scopes) == 1)
    return edits


def _quoted(data, tokens):
    """Keep doubled identifier quotes in a single grammar token.

    A marker absent from the entire input preserves both identity and byte
    length. The identifier check can conservatively reject long spellings.
    Never replace a quote in a string, a comment or at a token boundary.
    """
    ranges = [(i, j) for i, j, word in tokens if word == b"quoted" and data[i] == 34
              and b'""' in data[i+1:j-1]]
    if not ranges:
        return data, None, ()
    marker = next((bytes([c, c]) for c in b"~!^@#&?%" if c not in data), None)
    _need(marker, _LIMIT)
    _budget(len(ranges) <= 64, _LIMIT)
    masked = bytearray(data)
    for i, j in ranges:
        masked[i+1:j-1] = data[i+1:j-1].replace(b'""', marker)
    return bytes(masked), marker, ranges


class _ProjectionView:
    def __init__(self, data):
        _budget(len(data) <= 32768, _LIMIT)
        self.data = data
        tokens = list(_lex(data))
        self.edits = _edits(data, tokens)
        data, self.marker, quoted = _quoted(data, tokens)
        _need(self.edits or quoted)
        buf, last = bytearray(), 0
        self.insertions = []
        for index, added in self.edits:
            buf.extend(data[last:index])
            self.insertions.append((len(buf), added))
            buf.extend(added)
            last = index
        buf.extend(data[last:])
        parse = bytes(buf)
        self.root = Parser(languages.grammar("sql")).parse(parse).root_node
        _need(self.root.type == "program" and not self.root.has_error)
        _budget(self.root.descendant_count <= 4096, _LIMIT)
        _tokens(self.root, parse)
        for start, end in quoted:
            item = self._exact(start, end)
            _need(item and item.type in {"identifier", "literal"})
            self._original(item)
        self.no_input = set()
        for start, insertion in self.insertions:
            keyword = b"FROM" if insertion == _SOURCE else b"ASC"
            i, j = start+1, start+1+len(keyword)
            node = self.root.named_descendant_for_byte_range(i, j)
            _need(node and node.byte_range == (i, j) and node.parent is not None)
            parent = node.parent
            if insertion == _SOURCE:
                parts = _parts(parent)
                _need(node.type == "keyword_from" and parent.type == "from" and len(parts) >= 3
                      and _kinds(parts[:2]) == ("keyword_from", "relation")
                      and parts[1].text == b"_sf_input_" and parts[1].end_byte == start+len(insertion)-1
                      and parts[2].type in {"group_by", "order_by"}
                      and parts[2].start_byte == start+len(insertion))
                self.no_input.add(parent)
            else:
                _need(node.type == "keyword_asc" and parent.type == "direction"
                      and parent.parent and parent.parent.type == "order_target")
                parts = _parts(parent.parent)
                _need(len(parts) == 4 and parts[1] == parent and parts[2].type == "keyword_nulls"
                      and parts[2].start_byte == start+len(insertion)
                      and parts[3].type in {"keyword_first", "keyword_last"})

    def _original(self, node):
        i, j = node.byte_range
        removed = 0
        for start, added in self.insertions:
            if start >= j:
                break
            _need(start+len(added) <= i)
            removed += len(added)
        i, j = i-removed, j-removed
        restored = node.text.replace(self.marker, b'""') if self.marker else node.text
        _need(0 <= i < j <= len(self.data) and self.data[i:j] == restored)
        return dict(line=node.start_point.row+1, byteOffset=dict(start=i, end=j))

    def _exact(self, start, end):
        i = start + sum(len(s) for p, s in self.edits if p <= start)
        j = end + sum(len(s) for p, s in self.edits if p < end)
        node = self.root.named_descendant_for_byte_range(i, j)
        return node if node and node.byte_range == (i, j) else None

    def describe(self, file, start, end):
        if not (type(file) is str and len(file) <= 512 and type(start) is type(end) is int
                and 0 <= start < end <= len(self.data)):
            return None
        node = self._exact(start, end)
        if not node or node.type not in {"identifier", "literal"}:
            return None
        try:
            site = self._original(node)
        except _Unknown:
            return None
        try:
            kind, via, index, term = _bind(node, self.no_input)
            answer = _answer(file, site, kind, via, index, self._original(term))
            answer["assumptions"].append("local SELECT parse with PostgreSQL defaults and identifier quoting")
        except _Unknown as exc:
            if is_strict():
                raise (Exhausted if isinstance(exc, _Budget) else Unsupported)(str(exc)) from exc
            answer = _unresolved(site, str(exc))
        return site, answer


def project(data):
    try:
        return _ProjectionView(data)
    except _Budget as exc:
        if is_strict():
            raise Exhausted(str(exc)) from exc
        return None
    except (_Unknown, ImportError):
        return None
    except (ValueError, RecursionError) as exc:
        if is_strict():
            legacy_failure(exc)
        return None
