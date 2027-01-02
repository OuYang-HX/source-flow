"""Demand-driven caller paths. One independent presence space per invocation chain."""
from types import SimpleNamespace

from .arguments import _at
from .handle_syntax import call
from .model import children
from .name_checks import _ECMA
from .optional_links import Links, helper
from .optional_syntax import Lower, _EMPTY, _external, limit
from .range_links import path
from .range_program import need
from .range_reverse import Index, _site
from .structure import function_name
from .ticket_returns import _one


class _Local(Index):
    """Use the shared bounded path traversal with a single ordinary function table."""
    def __init__(self, links):
        self.links = links
        self.files = {fn:links.source for fn in links.table.values()}
        self.uses = {}
        limit(len(self.files) <= 128)
        for fn in self.files:
            body = fn.child_by_field_name("body")
            need(body, "missing caller body")
            pending = [body]
            while pending:
                n = pending.pop()
                if n.type in {"identifier","field_identifier","property_identifier"}:
                    need(n.text.isascii() and b"\\" not in n.text, "uncertain local call spelling")
                    self.uses.setdefault(n.text, []).append((fn,n))
                pending.extend(reversed(children(n)))

    def resolve(self, owner, node, ids):
        name, args = call(node, self.links.lang)
        fn = self.links.table.get(name.decode())
        need(fn and name not in ids, "missing or shadowed optional procedure")
        if self.links.lang in ("c","cpp"):
            need(fn.start_byte < node.start_byte, "procedure not yet declared")
        return fn, name, args

    def incoming(self, target):
        name = function_name(target, self.links.lang).encode()
        edges = []
        for owner, ref in self.uses.get(name, ()):
            site = _site(ref, self.links.lang)
            fn, _, _ = self.resolve(owner, site, {})
            need(fn == target, "unknown local procedure")
            edges.append((owner,site))
            limit(len(edges) <= 8)
        return edges


class _Frame(Lower):
    next_fn = None

    def transfer(self):
        if self.next_fn is None:
            return
        target, name, args = self.links.reverse.resolve(self.stack[-1], self.target, self.locals)
        need(target == self.next_fn and args == self.args, "changed optional call target")
        if self.lang in _ECMA | {"python"} and self.links.book is None:
            _external(self.stack[-1], {name})

    def assign(self, stmt, depth):
        # An earlier invocation of the very same projection has its own
        # observation route. Only plain reads can be passed at this earlier site.
        if self.next_fn is not None and stmt.type == "expression_statement":
            outer = _one(stmt)
            if outer.type in {"call","method_invocation","call_expression"}:
                fn, _, args = self.links.reverse.resolve(self.stack[-1], outer, self.locals)
                need(fn == self.next_fn and len(args) == len(self.args), "unmodeled preceding procedure")
                return dict(op="prior", site=self.at(outer), target=_at(self.links.reverse.files[fn], fn),
                            values=[dict(op="read", slot=self.slot(arg), site=self.at(arg)) for arg in args])
        return super().assign(stmt, depth)


def lower(flow, file, node, unit, policy):
    lang, owner = unit.lang, unit.node
    observer, selected = call(node, lang)
    provider = policy["provider"].encode()
    need(provider != observer and policy["argument"] < len(selected) <= 8, "invalid observer or argument")
    markers = {observer, provider}
    if lang in {"go", "rust"}:
        need(_EMPTY[lang] not in markers, "reserved empty marker")
        markers.add(_EMPTY[lang])
    links = Links(flow.ev, file, lang, owner, policy.get("helpers"), callers=policy.get("callers"))
    if "callers" in policy:
        if links.reverse is None:
            links.reverse = _Local(links)
        paths = links.reverse.paths(owner)
    else:
        paths = [[]]
    routes = []
    for route in paths:
        parent = SimpleNamespace(root=SimpleNamespace(count=0), markers=markers, lang=lang, links=links,
                                 stack=(), provider=provider)
        frames = []
        chain = [*route, (owner, node)]
        for i, (fn, target) in enumerate(chain):
            source = links.reverse.files[fn] if links.reverse else file
            params, body = helper(fn, lang, procedure=True)
            if not i:
                need(not params or policy.get("inputs") == "optional", "entry parameters need an explicit domain")
                parent.root.count = len(params)
            frame = _Frame.frame(parent, source, fn, params)
            frame.target = target
            frame.next_fn = chain[i+1][0] if i+1 < len(chain) else None
            frame.args = selected if frame.next_fn is None else links.reverse.resolve(fn, target, {})[2]
            program = frame.block(body)
            frame.transfer()
            frames.append(dict(scope=frame.at(fn), parameters=[frame.at(p) for p in params],
                               site=frame.at(target), program=program))
            parent = frame
        routes.append(frames)
    return routes


def _validate(f, frames, file):
    from .optional_value import _Proof
    limit(type(frames) is list and len(frames) <= 7)
    need(len(frames) >= (2 if "callers" in f else 1) and ("callers" in f or len(frames) == 1))
    providers, helpers, edges, ancestors = [], [], [], []
    slots = None
    for index, frame in enumerate(frames):
        scope, params, site = frame["scope"], frame["parameters"], frame["site"]
        source = path(scope["file"]) if f.get("callers") == "snapshot" else file
        final = index == len(frames) - 1
        proof = _Proof(source, dict(frame, argument=f["argument"] if final else -1, helpers=f.get("helpers")))
        need(type(params) is list and len(params) <= 8 and (slots is None or slots == len(params)))
        if index:
            edges.append(dict(site=frames[index-1]["site"], target=scope))
        else:
            need(not params or f.get("inputs") == "optional")
            providers.extend(params)
        for previous in ancestors:
            a, b = previous["byteOffset"], scope["byteOffset"]
            need(previous["file"] != source or a["end"] <= b["start"] or b["end"] <= a["start"],
                 "recursive optional path")
        ancestors.append(scope)
        proof.providers, proof.slots = providers, len(params)
        cursor = 0
        for p in params:
            cursor = proof.point(p, scope, cursor)
        proof.downstream = None if final else frames[index+1]["scope"]
        proof.block(frame["program"], scope, start=cursor)
        need(proof.observed, "unreachable transfer site")
        slots = proof.arity
        helpers.extend(proof.calls)
        limit(len(helpers) <= 24)
        if final:
            need(scope == f["scope"] and site == f["site"] and source == file)
    return providers, helpers, edges


def _solve(frames, row, index):
    from .optional_value import _resolve
    values = list(range(len(frames[0]["parameters"])))
    for frame in frames:
        values = _resolve(frame["program"], row, None, values)
        if values is None:
            return None
    return values[index]


def replay(f, file):
    from .optional_value import _some
    need(type(f["routes"]) is list and 1 <= len(f["routes"]) <= 8
         and ("callers" in f or len(f["routes"]) == 1))
    offset, providers, reached, missing, origins, calls, entries, seen = 0, [], [], [], [], [], [], set()
    for chain in f["routes"]:
        sources, helpers, edges = _validate(f, chain, file)
        identity = tuple((frame["site"]["file"], frame["site"]["byteOffset"]["start"]) for frame in chain)
        need(identity not in seen, "duplicate optional call path")
        seen.add(identity)
        size = 1 << len(sources)
        entries.append(dict(offset=offset, inputs=size, sourceOffset=len(providers), calls=edges,
                            parameters=len(chain[0]["parameters"])))
        for row in range(size):
            key = _solve(chain, row, f["argument"])
            if key is not None:
                reached.append(offset + row)
                origins.append(len(providers)+key if key >= 0 else -1)
                if not _some(key, row):
                    missing.append(offset + row)
        providers.extend(sources)
        calls.extend(helpers)
        offset += size
    need(reached, "no caller row reaches the selected argument")
    return dict(comparison="present" if missing else "absent", callerPaths=entries,
                providerSites=providers, reachedRows=reached, missingRows=missing, selectedOrigins=origins,
                reachedCount=len(reached), missingCount=len(missing),
                **(dict(calls=calls) if f.get("helpers") else {}))
