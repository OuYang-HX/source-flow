"""Bounded, name-directed candidate enumeration for one immutable snapshot.

The spelling is a filter only. A declaration still needs the ordinary direct
resolver and positional signature. Keep unclassifiable sites in every search.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from heapq import merge

from tree_sitter import Node, Query, QueryCursor

from .callers import CallerIndexExhausted, CallerIndexUnavailable, Incoming, _DIRECT, _key
from .direct_calls import IndexLimit, Unresolved
from .languages import LANGUAGES, analysis_group, grammar
from .model import children
from .structure import SyntaxIndexExhausted, _callee, _walk, enclosing, function_name

_MAX_SITES = 32_768
_MAX_FILE_NODES = 200_000
_MAX_JAVA_NODES = 2_000_000
_SMALL = 768


@lru_cache(maxsize=len(LANGUAGES))
def _query(lang):
    # Use the exact node set from Callers, including any secondary kind
    # recognized by a grammar. No query text comes from the snapshot.
    language = grammar(lang)
    kinds = [k for k in sorted(_DIRECT) if language.id_for_node_kind(k, True)]
    if not kinds:
        raise CallerIndexUnavailable("grammar has no direct call nodes")
    patterns = [f"({k}) @site" for k in kinds]
    extra = _import_kind(lang)
    if extra and language.id_for_node_kind(extra, True):
        patterns.append(f"({extra}) @binding")
    return Query(language, "\n".join(patterns))


def _import_kind(lang):
    if lang == "python":
        return "aliased_import"
    if analysis_group(lang) == "ecma":
        return "import_statement"
    return None


def _scan(lang, root, small):
    if small:
        sites, imports = [], []
        other = _import_kind(lang)
        for node, _ in _walk(root, root.descendant_count):
            if node.type in _DIRECT:
                sites.append(node)
            elif node.type == other:
                imports.append(node)
        return sites, imports
    cursor = QueryCursor(_query(lang))
    captures = cursor.captures(root)
    if cursor.did_exceed_match_limit:
        raise CallerIndexExhausted("caller syntax query limit exceeded")
    sites = captures.get("site", [])
    # Captures are returned in unspecified order. Match the original
    # preorder, including outer before inner calls with a shared prefix.
    sites.sort(key=lambda n: (n.start_byte, -n.end_byte))
    return sites, captures.get("binding", ())


@dataclass(frozen=True, slots=True)
class _Site:
    order: int
    file: str
    node: Node


@dataclass(slots=True)
class _Directory:
    roots: dict
    named: dict[str, list[_Site]]
    uncertain: list[_Site]
    total: int


def _ecma_bindings(stmt, imports, namespaces):
    # Match Modules._import's local names. Even an unrenamed import may
    # select an export whose declaration has a different spelling.
    clause = next((c for c in children(stmt) if c.type == "import_clause"), None)
    if clause is None or any(c.type == "type" for c in stmt.children):
        return
    for item in children(clause):
        if item.type == "identifier":
            imports.add(item.text)
        elif item.type == "namespace_import":
            namespaces.update(c.text for c in children(item) if c.type == "identifier")
        elif item.type == "named_imports":
            for spec in children(item):
                if any(c.type == "type" for c in spec.children):
                    continue
                local = spec.child_by_field_name("alias") or spec.child_by_field_name("name")
                if local is not None:
                    imports.add(local.text)


def _imported_call(node, imports, namespaces, escaped_namespace):
    fn = node.child_by_field_name("function")
    if fn is None:
        return False
    if fn.type == "identifier":
        return fn.text in imports or fn.text in namespaces
    if namespaces and fn.type == "member_expression":
        receiver = fn.child_by_field_name("object")
        if receiver is not None and receiver.type == "identifier":
            name = receiver.text
            return name in namespaces or b"\\" in name or escaped_namespace
    return False


def _build(callers, group):
    ev = callers.ev
    roots, size = {}, 0
    limit = callers.max_nodes
    if group == "java" and ev.java_index == "declarations" and limit == 200_000:
        limit = _MAX_JAVA_NODES
    for file in ev.files():
        lang = ev.language_of(file)
        if not lang:
            if group in {"c", "cpp"} and file.lower().endswith(".h"):
                raise CallerIndexUnavailable("ambiguous header in caller snapshot")
            continue
        if analysis_group(lang) != group:
            continue
        if len(roots) >= callers.max_files:
            raise CallerIndexExhausted("caller file limit exceeded")
        root = ev.root_of(file)
        if root is None or root.has_error:
            raise CallerIndexUnavailable("unavailable source in caller language group")
        size += root.descendant_count
        if size > limit or root.descendant_count > _MAX_FILE_NODES:
            raise CallerIndexExhausted("named caller syntax node limit exceeded")
        roots[file] = (lang, root)

    total = 0
    named, uncertain = defaultdict(list), []
    aliases = set()
    for file, (lang, root) in sorted(roots.items()):
        sites, bindings = _scan(lang, root, size <= _SMALL)
        if total + len(sites) > _MAX_SITES:
            raise CallerIndexExhausted("named caller directory limit exceeded")
        imports, namespaces = set(), set()
        for stmt in bindings:
            if group == "python":
                alias = stmt.child_by_field_name("alias")
                if alias is None or alias.end_byte - alias.start_byte > 256:
                    raise CallerIndexUnavailable("uncertain Python import spelling")
                aliases.add(_key(alias.text.decode(), lang))
            else:
                _ecma_bindings(stmt, imports, namespaces)
        escaped_namespace = any(b"\\" in name for name in namespaces)
        for node in sites:
            site = _Site(total, file, node)
            total += 1
            key = _key(_callee(node), lang)
            if (not key or "\\" in key or
                    ((imports or namespaces) and _imported_call(node, imports, namespaces, escaped_namespace))):
                uncertain.append(site)
            else:
                named[key].append(site)
    # Re-exports can cross Python files. Reserve each aliased spelling
    # throughout this language group, including attribute calls.
    for key in aliases:
        uncertain.extend(named.pop(key, ()))
    if aliases:
        uncertain.sort(key=lambda site: site.order)
    return _Directory(roots, dict(named), uncertain, total)


def _directory(callers, lang):
    group = analysis_group(lang)
    cache = callers._named_directories
    if group not in cache:
        try:
            cache[group] = _build(callers, group)
        except CallerIndexUnavailable as exc:
            cache[group] = (type(exc), str(exc))
        except (SyntaxIndexExhausted, RecursionError):
            cache[group] = (CallerIndexExhausted, "named caller syntax nesting limit exceeded")
    entry = cache[group]
    if isinstance(entry, tuple):
        error, message = entry
        raise error(message)
    return entry


class Search:
    """Charge each possible site once per answer, never per predecessor path."""

    def __init__(self, callers):
        self.callers = callers
        self.resolver = callers.resolver
        self.directory = None
        self.names = set()
        self.targets = defaultdict(list)
        self.cost = 0

    def report(self):
        return dict(sites=self.directory.total if self.directory is not None else None,
                    candidates=self.cost, names=len(self.names))

    def incoming(self, file, unit):
        lang = unit.lang
        key = _key(function_name(unit.node, lang), lang)
        if not key or "\\" in key:
            raise CallerIndexUnavailable("unavailable direct declaration name")
        if self.directory is None:
            self.directory = _directory(self.callers, lang)
        if key not in self.names:
            self._resolve(key)
        # Imported sites for this name may have been seen during an
        # earlier lookup. Preserve original call order across both lists.
        entries = self.targets.get((file, unit.node), ())
        return tuple(edge for _, edge in sorted(entries, key=lambda pair: pair[0]))

    def _resolve(self, key):
        directory = self.directory
        rows = directory.named.get(key, ())
        extra = () if self.names else directory.uncertain
        if self.cost + len(rows) + len(extra) > self.callers.max_calls:
            raise CallerIndexExhausted("named caller candidate limit exceeded")
        self.names.add(key)
        for row in merge(rows, extra, key=lambda s: s.order):
            self.cost += 1
            try:
                target = self.resolver.resolve(row.file, row.node)
            except IndexLimit:
                raise
            except Unresolved as exc:
                raise CallerIndexUnavailable("unresolved direct caller candidate") from exc
            if target.file not in directory.roots:
                raise CallerIndexUnavailable("resolved target outside caller language group")
            self.targets[target.file, target.unit].append(
                (row.order, Incoming(row.file, enclosing(row.node), row.node, target)))
