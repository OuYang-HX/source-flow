"""Snapshot-local file dependencies from uniquely resolved direct calls."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from tree_sitter import Node

from .direct_calls import Unresolved
from .languages import analysis_group
from .structure import CALLS, _walk, position

_EVIDENCE = 64
_LIMITATIONS = ("indirect calls and non-call references not modeled",
                "other language groups and build configurations not modeled")


def check_layers(source: str, target: str, layers: Mapping[str, int | str]) -> str:
    """Classify one resolved call. Consecutive horizontal levels deepen from 0."""
    caller, callee = layers.get(source), layers.get(target)
    for level in (caller, callee):
        if level != "utility" and (type(level) is not int or level < 0):
            return "unknown"
    if "utility" in (caller, callee):
        return "utility"
    if callee < caller:
        return "upward"
    if callee == caller:
        return "same"
    return "adjacent" if callee == caller + 1 else "skips"


def _components(forward, reverse):
    """Iterative Kosaraju over every file, including disconnected components."""
    seen, order = set(), []
    for root in forward:
        if root in seen:
            continue
        seen.add(root)
        stack = [(root, iter(forward[root]))]
        while stack:
            file, children = stack[-1]
            child = next(children, None)
            if child is None:
                order.append(file)
                stack.pop()
            elif child not in seen:
                seen.add(child)
                stack.append((child, iter(forward[child])))

    seen.clear()
    members = {}
    for root in reversed(order):
        if root in seen:
            continue
        seen.add(root)
        pending, files = [root], []
        while pending:
            file = pending.pop()
            files.append(file)
            for parent in reverse[file]:
                if parent not in seen:
                    seen.add(parent)
                    pending.append(parent)
        # Store one tuple per component even for a long ring.
        members.update(dict.fromkeys(files, tuple(sorted(files))))
    return members


@dataclass(slots=True)
class _Graph:
    members: dict[str, tuple[str, ...]]
    outgoing: dict[str, list[tuple[Node, str, Node]]]
    unresolved: dict[str, list[tuple[Node, str]]]
    unresolved_count: int


class Dependencies:
    """Build once per requested language group. Never infer modules from paths."""

    def __init__(self, evaluator, resolver, *, max_files=2048, max_nodes=200_000,
                 max_edges=4096, max_steps=12_288):
        if evaluator is not resolver.ev:
            raise ValueError("direct calls belong to a different snapshot")
        if any(type(n) is not int or n < 0 for n in (max_files, max_nodes, max_edges, max_steps)):
            raise ValueError("invalid dependency budget")
        self.ev, self.resolver = evaluator, resolver
        self.max_files, self.max_nodes = max_files, max_nodes
        self.max_edges, self.max_steps = max_edges, max_steps
        self._groups: dict[str, _Graph | str] = {}

    def _build(self, group):
        # Native C/C++ and Rust direct lookups are file-local. SQL has no
        # supported direct-call resolver. Empty graphs would be misleading.
        if group not in {"python", "ecma", "java", "go"}:
            raise ValueError("cross-file calls unsupported for language group")
        roots, remaining = {}, self.max_nodes
        for file in self.ev.files():
            lang = self.ev.language_of(file)
            if not lang or analysis_group(lang) != group:
                continue
            if len(roots) >= self.max_files:
                raise ValueError("dependency file limit exceeded")
            root = self.ev.root_of(file)
            if root is None:
                raise ValueError("source unavailable in dependency language group")
            remaining -= root.descendant_count
            if remaining < 0:
                raise ValueError("dependency syntax node limit exceeded")
            roots[file] = root

        # Precharge one vertex and one arc visit per DFS pass. Every
        # attempted lookup also costs a step and consumes an edge slot,
        # even for duplicate, same-file and unresolved sites.
        steps = self.max_steps - 2 * len(roots)
        if steps < 0:
            raise ValueError("dependency step limit exceeded")
        forward = {file: set() for file in roots}
        reverse = {file: set() for file in roots}
        outgoing = {file: [] for file in roots}
        unresolved = {file: [] for file in roots}
        slots = self.max_edges
        for file in sorted(roots):
            root = roots[file]
            for site, _ in _walk(root, root.descendant_count):
                if site.type not in CALLS:
                    continue
                if slots == 0:
                    raise ValueError("dependency edge limit exceeded")
                if steps == 0:
                    raise ValueError("dependency step limit exceeded")
                slots -= 1
                steps -= 1
                try:
                    target = self.resolver.resolve(file, site)
                except Unresolved as exc:
                    unresolved[file].append((site, str(exc)))
                    continue
                if target.file == file:
                    continue
                if target.file not in roots:
                    raise ValueError("call target outside dependency language group")
                if target.file not in forward[file]:
                    steps -= 2
                    if steps < 0:
                        raise ValueError("dependency step limit exceeded")
                    forward[file].add(target.file)
                    reverse[target.file].add(file)
                outgoing[file].append((site, target.file, target.unit))
        return _Graph(_components(forward, reverse), outgoing, unresolved,
                      sum(map(len, unresolved.values())))

    def describe(self, file: str, node: Node) -> dict:
        """The selected node identifies a file. SCCs concern only resolved edges."""
        root = self.ev.root_of(file)
        if root is None or not isinstance(node, Node) or (
                node != root and self.ev.exact_node(file, *node.byte_range) != node):
            raise ValueError("dependency query outside this snapshot")
        group = analysis_group(self.ev.language_of(file))
        if group not in self._groups:
            try:
                self._groups[group] = self._build(group)
            except (ValueError, RecursionError) as exc:
                # A failed group must not be rebuilt for each query, nor may
                # a partial DFS be reported as evidence of an acyclic file.
                self._groups[group] = (str(exc) if isinstance(exc, ValueError)
                                       else "dependency nesting limit exceeded")
        graph = self._groups[group]
        result = dict(complete=False, basis="resolved-direct-calls", group=group, file=file,
                      reasons=list(_LIMITATIONS), subgraphComplete=False, cyclic=None, component=None)
        if isinstance(graph, str):
            result["reasons"].append(graph)
            return result
        members = graph.members[file]
        outgoing, unresolved = graph.outgoing[file], graph.unresolved[file]
        truncated = max(len(outgoing), len(unresolved)) > _EVIDENCE
        if truncated:
            result["reasons"].append("dependency evidence limit exceeded")
        if graph.unresolved_count:
            result["reasons"].append("unresolved calls in language group")
        # A witnessed cycle survives missing edges. A singleton does not
        # exclude a cycle through an unresolved site in a different file.
        cyclic = True if len(members) > 1 else (None if graph.unresolved_count else False)
        return dict(result, subgraphComplete=not graph.unresolved_count and not truncated,
                    component=list(members), cyclic=cyclic, outgoingCount=len(outgoing),
                    outgoing=[dict(position(site), target=dict(position(unit), file=name))
                              for site, name, unit in outgoing[:_EVIDENCE]],
                    groupUnresolvedCount=graph.unresolved_count, unresolvedCount=len(unresolved),
                    unresolved=[dict(position(site), reason=reason)
                                for site, reason in unresolved[:_EVIDENCE]])
