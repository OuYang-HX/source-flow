"""Verify lexical ownership of a postorder expression stream with inlined calls."""
from .range_program import limit, need
from .review_inputs import _site


MAX_CALLS = 24


def inside(at, region):
    return (_site(at) and at["file"] == region["file"] and at["line"] >= region["line"]
            and region["byteOffset"]["start"] <= at["byteOffset"]["start"]
            and at["byteOffset"]["end"] <= region["byteOffset"]["end"])


class Frames:
    """Match actuals to new formals. A callee can export only its last expression."""

    def __init__(self, rows, scope, mode):
        self.owner = [None] * len(rows)
        self.scopes = {None: scope}
        self.trace = []
        calls = [i for i, row in enumerate(rows) if row["op"] == "invoke"]
        need(mode in ("local", "snapshot") or not calls)
        limit(len(calls) <= MAX_CALLS)
        # Outer returns come last. Walking backwards gives each nested body
        # an uninterrupted subrange of its parent's expression stream.
        for i in reversed(calls):
            call = rows[i]
            parent = self.owner[i]
            first, target = call["first"], call["scope"]
            need(type(first) is int and 0 <= first < i and type(call["result"]) is int
                 and call["result"] == i-1 and _site(target)
                 and (mode == "snapshot" or target["file"] == scope["file"]))
            need(all(k == parent for k in self.owner[first:i]), "crossing helper scopes")
            self.owner[first:i] = [i] * (i-first)
            self.scopes[i] = target
            level = 1
            while True:
                need(target != self.scopes[parent], "recursive helper scope")
                if parent is None:
                    break
                parent = self.owner[parent]
                level += 1
            limit(level <= 6)
        params = set()
        for i in calls:
            call = rows[i]
            first, args, target = call["first"], call["arguments"], call["scope"]
            site = call["site"]
            need(inside(site, self.scopes[self.owner[i]]) and type(args) is list and len(args) <= 8)
            need(first + len(args) < i and self.owner[i-1] == i)
            cursor, form = site["byteOffset"]["start"], target["byteOffset"]["start"]
            prev = -1
            for n, actual in enumerate(args):
                k = first + n
                p = rows[k]
                need(type(actual) is int and prev < actual < first and self.owner[actual] == self.owner[i])
                arg = rows[actual]["site"]
                need(inside(arg, site) and cursor < arg["byteOffset"]["start"]
                     and arg["byteOffset"]["end"] < site["byteOffset"]["end"])
                need(self.owner[k] == i and p["op"] == "parameter" and type(p["actual"]) is int
                     and p["actual"] == actual and inside(p["site"], target)
                     and form < p["site"]["byteOffset"]["start"])
                form = p["site"]["byteOffset"]["end"]
                cursor, prev = arg["byteOffset"]["end"], actual
                params.add(k)
            returned = rows[i-1]["site"]
            need(inside(returned, target) and form < returned["byteOffset"]["start"])
            self.trace.append(dict(call=site, scope=target, returned=returned, arity=len(args)))
        for i, row in enumerate(rows):
            need((row["op"] == "parameter") == (i in params))
            need(inside(row["site"], self.scopes[self.owner[i]]))

    def same(self, i, j):
        need(self.owner[i] == self.owner[j], "expression crosses a helper boundary")
