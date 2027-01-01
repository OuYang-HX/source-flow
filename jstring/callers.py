"""Reverse positional argument edges in a bounded, explicit source snapshot.

A query starts at a read or expression and follows the same local edges as
'slice'. At each formal parameter it continues only at direct calls whose
declaration and positional signature could be resolved. This is a lexical
relation, not a proof of reachability, runtime dispatch or a parameter value.
"""
from __future__ import annotations

from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass
from unicodedata import normalize

from tree_sitter import Node

from .direct_calls import IndexLimit, Target, Unresolved, parameters
from .languages import analysis_group
from .scalar import scalar
from .structure import FUNCTIONS, SyntaxIndexExhausted, _callee, _walk, function_name, position

_DIRECT = {"call", "method_invocation", "call_expression"}
_LIMITATIONS = ("explicit snapshot only", "indirect calls and external entries are not enumerated",
                "local operand dependencies exclude heap and control dependence")


@dataclass(frozen=True, slots=True)
class Incoming:
    file: str
    owner: Node
    site: Node
    target: Target


@dataclass(slots=True)
class _Index:
    calls: dict[tuple[str, Node], list[Incoming]]
    unresolved: Counter
    count: int
    limited: bool = False
    _opaque: bool | None = None

    def possible_unresolved(self, name: str | None, lang: str) -> bool:
        """Caller assumes direct name resolution, excluding aliases and dynamic dispatch.

        A missing or escaped spelling cannot exclude *any* symbol. Index keys
        already use the same language normalization as the declaration.
        """
        if not self.unresolved:
            return False
        if self._opaque is None:
            self._opaque = any(not name or "\\" in name for name in self.unresolved)
        if self._opaque or not name or "\\" in name:
            return True
        return bool(self.unresolved.get(_key(name, lang)))


def _key(name: str | None, lang: str):
    if name is None:
        return None
    if lang == "python":
        return normalize("NFKC", name)
    if lang == "rust":
        return normalize("NFC", name.removeprefix("r#"))
    return name


def _span(node):
    return {"start": node.start_byte, "end": node.end_byte}


def _closed(node, lang):
    # A folded short-circuit expression may still contain local operands.
    # Only use the scalar shortcut when no identifier can be skipped.
    if node.type in FUNCTIONS or node.descendant_count > 256 or "identifier" in node.type:
        return False
    if node.named_child_count and any("identifier" in n.type for n, _ in _walk(node, 256)):
        return False
    return scalar(node, lang)["complete"]


class CallerIndexUnavailable(ValueError):
    """An explicit source group cannot be indexed."""


class CallerIndexExhausted(CallerIndexUnavailable):
    """The reverse index hit a structural or work bound."""


class Callers:
    """Share a lazy reverse index within one immutable Inspector."""

    def __init__(self, evaluator, resolver, unit_for, *, max_files=2048, max_nodes=200_000,
                 max_calls=4096, max_depth=8, max_edges=256, max_work=8192):
        if evaluator is not resolver.ev:
            raise ValueError("direct calls belong to a different snapshot")
        limits = (max_files, max_nodes, max_calls, max_depth, max_edges, max_work)
        if any(type(n) is not int or n < 0 for n in limits) or max_depth > 32:
            raise ValueError("invalid caller budget")
        self.ev, self.resolver, self.unit_for = evaluator, resolver, unit_for
        self.max_files, self.max_nodes, self.max_calls = max_files, max_nodes, max_calls
        self.max_depth, self.max_edges, self.max_work = max_depth, max_edges, max_work
        self._groups: dict[str, _Index | tuple[type[CallerIndexUnavailable], str]] = {}
        self._named_directories = {}
        self._answers = OrderedDict()
        self._context_declarations = None
        self._projected_reports = None
        self._projected_scopes = None
        self._writer_plans = None
        self._length_builtins = None
        self._next_scope = None
        self._weight = 0

    def length_builtin(self, file, unit):
        if self._length_builtins is None:
            from .builtin_names import BuiltinNames
            self._length_builtins = BuiltinNames(self.ev)
        return self._length_builtins.builtin(file, unit, "len")

    def _known_scope(self, key):
        scopes = self._projected_scopes
        if scopes is not None and key in scopes:
            self._next_scope = None
            scopes.move_to_end(key)
            return scopes[key]
        return None

    def _remember_scope(self, key, names):
        # A sequential scan must not displace four busy modules. At capacity
        # admit the next scope only on a second consecutive visit. The extra
        # marker contains a file and node id, never a tree or a name table.
        if len(names) > 128:
            return
        scopes = self._projected_scopes
        if scopes is None:
            scopes = self._projected_scopes = OrderedDict()
        if len(scopes) >= 4 and key not in scopes:
            if self._next_scope != key:
                self._next_scope = key
                return
            scopes.popitem(last=False)
        self._next_scope = None
        scopes[key] = names

    def _build(self, group):
        roots, remaining = {}, self.max_nodes
        for file in self.ev.files():
            lang = self.ev.language_of(file)
            if not lang or analysis_group(lang) != group:
                continue
            if len(roots) >= self.max_files:
                raise CallerIndexExhausted("caller file limit exceeded")
            root = self.ev.root_of(file)
            if root is None:
                raise CallerIndexUnavailable("unavailable source in caller language group")
            remaining -= root.descendant_count
            if remaining < 0:
                raise CallerIndexExhausted("caller syntax node limit exceeded")
            roots[file] = (lang, root)
        calls = defaultdict(list)
        unresolved, total, limited = Counter(), 0, False
        for file, (lang, root) in sorted(roots.items()):
            for site, owner in _walk(root, root.descendant_count):
                if site.type not in _DIRECT:
                    continue
                total += 1
                if total > self.max_calls:
                    raise CallerIndexExhausted("caller site limit exceeded")
                try:
                    target = self.resolver.resolve(file, site)
                except Unresolved as exc:
                    limited |= isinstance(exc, IndexLimit)
                    unresolved[_key(_callee(site), lang)] += 1
                    continue
                if target.file not in roots:
                    raise CallerIndexUnavailable("resolved target outside caller language group")
                calls[target.file, target.unit].append(Incoming(file, owner, site, target))
        return _Index(dict(calls), unresolved, total, limited)

    def index(self, lang: str) -> _Index:
        group = analysis_group(lang)
        if group not in self._groups:
            try:
                self._groups[group] = self._build(group)
            except CallerIndexUnavailable as exc:
                self._groups[group] = (type(exc), str(exc))
                raise
            except (SyntaxIndexExhausted, RecursionError) as exc:
                message = ("caller index nesting limit exceeded" if isinstance(exc, RecursionError)
                           else str(exc))
                self._groups[group] = (CallerIndexExhausted, message)
                raise CallerIndexExhausted(message) from exc
        graph = self._groups[group]
        if isinstance(graph, tuple):
            error, message = graph
            raise error(message)
        return graph

    def describe(self, file, node, unit):
        # Inspector detaches JSON containers before handing them to callers.
        # Limit both the number and combined size of cached explanations.
        key = file, node, unit.node
        if key in self._answers:
            self._answers.move_to_end(key)
            return self._answers[key][0]
        query = _Query(self)
        try:
            if self.ev.exact_node(file, *node.byte_range) != node:
                raise ValueError("caller query outside snapshot")
            if unit.lang == "sql" or unit.node.type not in FUNCTIONS:
                raise ValueError("requires a supported function")
            query.expand(file, node, unit, 0)
        except (ValueError, RecursionError) as exc:
            query.reasons.add(str(exc) if isinstance(exc, ValueError) else "caller nesting limit exceeded")
        result = query.result()
        weight = 1 + 4 * len(query.edges) + len(query.proof) + len(query.open) + len(query.reasons)
        self._answers[key] = result, weight
        self._weight += weight
        while len(self._answers) > 128 or self._weight > 4096:
            self._weight -= self._answers.popitem(last=False)[1][1]
        return result


class _Query:
    def __init__(self, callers):
        self.callers = callers
        self.work = callers.max_work
        self.active, self.finished = set(), set()
        self.reasons, self.open = set(), []
        self.edges, self.proof = [], {}
        self.index = None

    def charge(self, amount):
        self.work -= amount
        if self.work < 0:
            raise ValueError("caller traversal limit exceeded")

    def note(self, file, role, loc):
        offsets = loc["byteOffset"]
        key = (file, role, offsets["start"], offsets["end"])
        if key not in self.proof:
            if len(self.proof) >= 512:
                raise ValueError("caller evidence limit exceeded")
            self.proof[key] = dict(file=file, role=role, line=loc["line"], byteOffset=offsets)

    def boundary(self, file, node, index, reason):
        self.reasons.add(reason)
        if len(self.open) >= 64:
            raise ValueError("caller boundary limit exceeded")
        self.open.append(dict(file=file, parameterIndex=index, reason=reason, **position(node)))

    def expand(self, file, node, unit, depth):
        self.charge(1)
        # Literals and closed scalar operators do not require an incoming
        # index or a CFG. Never use a previously propagated value to discard
        # a lexical dependency.
        if _closed(node, unit.lang):
            self.note(file, "closed-expression", position(node))
            return
        if unit.node.type not in FUNCTIONS:
            self.reasons.add("actual outside a supported function")
            return
        if node.type == "identifier" and node in unit.ir.params:
            selected = [node]
        else:
            local = unit.data_slice.describe(node)
            if not local["complete"]:
                self.reasons.update(local["reasons"])
                return
            self.charge(len(local["uses"]) + len(local["definitions"]) + local["links"])
            if local["unassignedUses"]:
                self.reasons.add("local read may have no definition")
            for row in local["definitions"]:
                self.note(file, "definition", row)
                if "expression" in row:
                    self.note(file, "operand", row["expression"])
            selected = [unit.reaching.def_nodes[i] for i in local["parameterDefinitions"]]
        if not selected:
            return
        try:
            formal = parameters(unit.node, unit.lang)
        except Unresolved as exc:
            self.reasons.add(str(exc))
            return
        for parameter in selected:
            if parameter not in formal:
                self.reasons.add("unmapped formal parameter")
                continue
            self.follow(file, unit, formal.index(parameter), parameter, depth)

    def follow(self, file, unit, index, parameter, depth):
        slot = (file, unit.node, index)
        if slot in self.active:
            self.boundary(file, parameter, index, "recursive caller dependency")
            return
        if slot in self.finished:
            return
        if depth >= self.callers.max_depth:
            self.boundary(file, parameter, index, "caller depth limit exceeded")
            return
        self.charge(1)
        if self.index is None:
            self.index = self.callers.index(unit.lang)
        group = self.index
        name = _key(function_name(unit.node, unit.lang), unit.lang)
        if group.unresolved.get(name) or group.unresolved.get(None):
            self.boundary(file, parameter, index, "unresolved direct caller candidate")
        sites = group.calls.get((file, unit.node), ())
        if not sites:
            self.boundary(file, parameter, index, "no resolved caller in snapshot")
        self.active.add(slot)
        for site in sites:
            self.charge(1)
            if len(self.edges) >= self.callers.max_edges:
                raise ValueError("caller edge limit exceeded")
            if index >= len(site.target.params) or site.target.params[index] != parameter:
                raise ValueError("caller signature disagreement")
            actual = site.target.arguments[index]
            self.edges.append(dict(kind="parameter-argument", callerFile=site.file, calleeFile=file,
                                   calleeByteOffset=_span(unit.node), parameterIndex=index,
                                   parameterByteOffset=_span(parameter), argumentByteOffset=_span(actual),
                                   callByteOffset=_span(site.site), depth=depth + 1))
            self.note(site.file, "call", position(site.site))
            lang = self.callers.ev.language_of(site.file)
            caller = self.callers.unit_for(site.owner, lang)
            self.expand(site.file, actual, caller, depth + 1)
        self.active.remove(slot)
        self.finished.add(slot)

    def result(self):
        return dict(kind="parameter-callers", scope="snapshot-direct", complete=not self.reasons,
                    reasons=sorted(self.reasons), limitations=list(_LIMITATIONS), edges=self.edges,
                    openParameters=self.open, evidence=list(self.proof.values()),
                    indexUsed=self.index is not None,
                    unresolvedSites=self.index.unresolved.total() if self.index is not None else None)
