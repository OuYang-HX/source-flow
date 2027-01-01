"""Bounded reverse walks from a selected direct call under named entry assumptions."""
from __future__ import annotations

from collections import OrderedDict, deque
import re

from .callers import CallerIndexExhausted, CallerIndexUnavailable
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .languages import analysis_group
from .named_callers import Search
from .structure import SyntaxIndexExhausted, enclosing, function_name, position
from .symbols import _modifiers

_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,127}")
_FUNCTIONS = {
    "java": "method_declaration", "c": "function_definition", "cpp": "function_definition",
    "python": "function_definition", "go": "function_declaration", "rust": "function_item",
    **dict.fromkeys(("javascript", "typescript", "tsx", "arkts"), "function_declaration"),
}


def _need(ok, message):
    if not ok:
        raise Unsupported(message)


def _point(file, node):
    return dict(file=file, **position(node))


def _ordinary(root, lang, method):
    _need(method.type == _FUNCTIONS.get(lang) and method.child_by_field_name("body")
          and not method.has_error and _IDENTIFIER.fullmatch(function_name(method, lang) or ""),
          "expected a named ordinary function")
    if lang == "java":
        body = method.parent
        _need(body and body.type == "class_body" and body.parent and body.parent.parent == root
              and "static" in _modifiers(method), "expected a top-level static method")
    else:
        _need(method.parent == root, "expected a top-level function")


def _declarations(callers, file, root, lang):
    # A small per-snapshot directory only for explicitly named entry files.
    cache = callers._context_declarations
    if cache is None:
        cache = callers._context_declarations = OrderedDict()
    if file in cache:
        cache.move_to_end(file)
        return cache[file]
    remaining = 4096
    scopes = [root]
    names = {}
    while scopes:
        scope = scopes.pop()
        remaining -= scope.named_child_count
        if remaining < 0:
            raise Exhausted("entry declaration limit exceeded")
        for decl in scope.named_children:
            if lang == "java" and decl.type == "class_declaration":
                body = decl.child_by_field_name("body")
                if body:
                    scopes.append(body)
            if decl.type == _FUNCTIONS[lang]:
                name = function_name(decl, lang)
                if name:
                    names[name] = decl if name not in names else None
    cache[file] = names
    if len(cache) > 8:
        cache.popitem(last=False)
    return names


def remember(plans,key,value):
    # Bounded to this decide_many call. No negative cache for failed lookups.
    if len(plans)>=4:
        plans.pop(next(iter(plans)))
    plans[key] = value


class _Paths:
    def __init__(self, callers, file, lang):
        self.callers = callers
        self.search = Search(callers)
        self.current = None
        self.ev = callers.ev
        self.group = analysis_group(lang)
        self.edges = {}
        self.depth = min(8, callers.max_depth)
        self.remaining = min(128, callers.max_edges)
        self.work = min(8192, callers.max_work)
        self.visited = 0
        self.file = file

    def source(self, file):
        lang = self.ev.language_of(file)
        root = self.ev.root_of(file)
        _need(len(file) <= 1024 and root and not root.has_error and lang in _FUNCTIONS
              and analysis_group(lang) == self.group, "missing or unsuitable context source")
        return root, lang

    def function(self, pair):
        file, method = pair
        root, lang = self.source(file)
        if self.current is None:
            _ordinary(root, lang, method)
        else:
            self.current.member(file,method)
        return lang

    def entry(self, options, key):
        file = options.get(key + "File", self.file)
        root, lang = self.source(file)
        decl = _declarations(self.callers, file, root, lang).get(options[key])
        _need(decl, "missing or ambiguous entry declaration")
        if "receiver" in options:
            from .current_instance import Current
            if self.current is None:
                self.current = Current(self.callers,file,decl)
                self.search.resolver = self.current
            else:
                self.current.member(file,decl)
        else:
            _ordinary(root, lang, decl)
        return file, decl

    def parents(self, pair):
        if pair not in self.edges:
            if len(self.edges) >= 64:
                raise Exhausted("context declaration limit exceeded")
            file, method = pair
            unit = self.callers.unit_for(method, self.function(pair))
            edges = self.search.incoming(file, unit)
            self.remaining -= len(edges)
            if self.remaining < 0:
                raise Exhausted("context edge limit exceeded")
            self.edges[pair] = edges
        return self.edges[pair]

    def route(self, seed, entry, suffix, *, through=None):
        # One bit distinguishes a visit before and after encountering the
        # selected callee. Without this bit, a short path can hide reentry.
        pending = deque([(seed, suffix, through is None or through == seed)])
        seen = set()
        limited = False
        while pending:
            here, calls, active = pending.popleft()
            if here == entry and active and calls and len(calls) <= self.depth:
                return calls
            state = here, active, bool(calls)
            if state in seen:
                continue
            seen.add(state)
            self.visited += 1
            if len(calls) > self.depth:
                limited = True
                continue
            parents = self.parents(here)
            self.work -= 1 + len(parents)
            if self.work < 0:
                raise Exhausted("context work limit exceeded")
            for edge in parents:
                caller = edge.file, edge.owner
                self.function(caller)
                pending.append((caller, ((edge.file, edge.site),) + calls, active or caller == through))
        if limited:
            raise Exhausted("context path depth exceeded")
        return None

    def solve(self, node, options, plans=None):
        entry = self.entry(options, "entry")
        owner = self.file, enclosing(node)
        self.function(owner)
        _need(node.type in {"call", "call_expression", "method_invocation"},
              "expected a whole ordinary direct call")
        resolved = self.search.resolver.resolve(self.file, node)
        target = resolved.file, resolved.unit
        self.function(target)
        model = options["model"]
        via = target if model == "reentry" else None
        last = ((self.file,node),)
        # Only entry queries have a predecessor search independent of
        # the selected callee. Recheck the target at every selection.
        reuse = model=="entry" and plans is not None and owner!=entry
        key = model,owner,entry,options.get("receiver")
        cached = plans.get(key) if reuse else None
        if cached is None:
            selected = self.route(owner,entry,last,through=via)
            if reuse:
                prefix = selected[:-1] if selected else None
                remember(plans,key,(prefix,self.visited,self.search.report()))
        else:
            prefix,self.visited,report = cached
            selected = prefix+last if prefix is not None else None
        results = [("entry", entry, selected)]
        if model == "shared-target":
            other = self.entry(options, "other")
            _need(entry != other, "expected distinct context entry declarations")
            results.append(("other", other, self.route(target, other, ())))
        evidence = [dict(role=key, declaration=_point(*decl), found=sites is not None,
                         calls=[_point(*site) for site in sites or ()]) for key, decl, sites in results]
        found = all(row["found"] for row in evidence)
        return dict(complete=True, status="solved", comparison="present" if found else "absent",
                    target=_point(*target), evidence=evidence, visited=self.visited,
                    search=self.search.report() if cached is None else report)


def describe(callers, file, node, lang, *, contract, _plans=None):
    answer = dict(kind="call-contexts", model=contract["model"], status="unsupported",
                  comparison="unknown", complete=False, reasons=[], evidence=[],
                  assumptions=["explicit snapshot and named entries only, stable direct calls without aliases",
                               "syntactic invocation routes, no path feasibility or scheduler inference"])
    try:
        _need(lang in _FUNCTIONS, "expected an ordinary procedure language")
        paths = _Paths(callers,file,lang)
        answer.update(paths.solve(node,contract,_plans))
        if paths.current:
            paths.current.evidence(answer,answer["assumptions"])
    except (Exhausted, IndexLimit, CallerIndexExhausted, SyntaxIndexExhausted, RecursionError) as exc:
        answer.update(status="exhausted", reasons=[str(exc) or "context nesting limit exceeded"])
    except (Unsupported, Unresolved, CallerIndexUnavailable) as exc:
        answer.update(reasons=[str(exc) or "unsupported direct context"])
    return answer
