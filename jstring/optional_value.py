"""Replay optional origin identities for an explicitly selected call argument."""
import re

from .argument_sources import _LANGUAGES
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .optional_syntax import Lower, limit
from .shape_schema import digest


_NOTES = [
    "the named external zero-argument provider independently returns a present value or the language's empty marker",
    "ordinary by-value locals and built-in absence tests, including copyable Option values in Rust",
    "one bit per provider site in the prefix, low bit first, set means present, untaken sites are free",
    "the question is whether the selected argument can be empty on any reaching row",
]


def bind(obj):
    from .contracts import _require, _shape
    _shape(obj, "provider", "argument", *(k for k in ("helpers","callers","inputs") if k in obj))
    _require("inputs" not in obj or obj["inputs"] == "optional", "expected independent optional inputs")
    _require("callers" not in obj or obj["callers"] in ("local","locals","snapshot"),
             "expected local or snapshot optional callers")
    _require("helpers" not in obj or "callers" not in obj
             or (obj["helpers"] == "snapshot") == (obj["callers"] == "snapshot"),
             "expected one shared optional lookup scope")
    _require("helpers" not in obj or obj["helpers"] in ("local", "locals", "snapshot"),
             "expected local or snapshot optional helpers")
    _require(type(obj["provider"]) is str and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", obj["provider"])
             and type(obj["argument"]) is int and 0 <= obj["argument"] < 8, "invalid optional provider or argument")
    return obj.copy()


def unknown(reason):
    return dict(kind="optional-value", comparison="unknown", complete=False, status="unsupported",
                assumptions=[], reasons=[reason])


def _need(ok, reason="incomplete optional value evidence"):
    if not ok:
        raise Unsupported(reason)


class _Proof:
    def __init__(self, file, f):
        self.file, self.selected, self.index = file, f["site"], f["argument"]
        self.providers, self.slots, self.steps, self.observed = [], 0, 0, False
        self.mode, self.stack, self.calls = f.get("helpers"), [f["scope"]], []
        self.downstream, self.arity, self.prior_arity = None, None, None
        self.point(f["scope"])

    def point(self, p, scope=None, start=0, *, prefix=False):
        from .review_inputs import _site
        from .review_sharing import _inside
        _need(_site(p) and p["file"] == self.file and p["byteOffset"]["start"] >= start
              and (scope is None or _inside(p, scope) or prefix and p["line"] == scope["line"]
                   and p["byteOffset"]["start"] == scope["byteOffset"]["start"]
                   and p["byteOffset"]["end"] < scope["byteOffset"]["end"]))
        self.steps += 1
        limit(self.steps <= 256)
        return p["byteOffset"]["end"]

    def slot(self, item):
        _need(type(item["slot"]) is int and 0 <= item["slot"] < self.slots)

    def test(self, term, scope, depth=0, start=0):
        limit(depth <= 12)
        site, op = term["site"], term["op"]
        end = self.point(site, scope, start, prefix=depth > 0)
        if op in ("and", "or"):
            middle = self.test(term["left"], site, depth + 1)
            self.test(term["right"], site, depth + 1, middle)
        elif op == "not":
            self.test(term["term"], site, depth + 1)
        else:
            _need(op in ("some", "none"))
            self.slot(term)
        return end

    def invoke(self, item):
        from .range_links import path
        outer, inner = item["site"], item["scope"]
        args, params = item["arguments"], item["parameters"]
        _need(self.mode and type(args) is list and type(params) is list and len(args) == len(params) <= 8)
        limit(len(self.stack) <= 6 and len(self.calls) < 24)
        self.calls.append(dict(site=outer, target=inner))
        current = 0
        for arg in args:
            current = self.value(arg, outer, current)
        old, slots = self.file, self.slots
        if self.mode == "snapshot":
            self.file = path(inner["file"])
        self.point(inner)
        for ancestor in self.stack:
            if ancestor["file"] == self.file:
                a, b = ancestor["byteOffset"], inner["byteOffset"]
                _need(a["end"] <= b["start"] or b["end"] <= a["start"])
        current = 0
        for p in params:
            current = self.point(p, inner, current)
        self.stack.append(inner)
        self.slots = len(params)
        self.block(item["body"], inner, start=current)
        self.stack.pop()
        self.file, self.slots = old, slots

    def value(self, item, scope, start=0):
        end = self.point(item["site"], scope, start)
        if item["op"] == "pick":
            _need(type(item["source"]) is int and item["source"] == len(self.providers))
            limit(len(self.providers) < 8)
            self.providers.append(item["site"])
        elif item["op"] == "invoke":
            self.invoke(item)
        elif item["op"] == "read":
            self.slot(item)
        else:
            _need(item["op"] == "empty")
        return end

    def block(self, program, scope, depth=0, start=0):
        limit(depth <= 12)
        _need(type(program) is list and len(program) <= 64)
        for i, item in enumerate(program):
            op, site = item["op"], item["site"]
            start = self.point(site, scope, start)
            if op == "if":
                current = self.test(item["test"], site)
                current = self.block(item["yes"], site, depth + 1, current)
                self.block(item["no"], site, depth + 1, current)
            elif op == "prior":
                _need(len(self.stack) == 1 and self.downstream and item["target"] == self.downstream
                      and type(item["values"]) is list and len(item["values"]) <= 8)
                current = 0
                _need(self.prior_arity in (None, len(item["values"])))
                self.prior_arity = len(item["values"])
                for arg in item["values"]:
                    _need(arg["op"] == "read")
                    current = self.value(arg, site, current)
            elif op == "observe":
                _need(len(self.stack) == 1 and not self.observed and site == self.selected and type(item["values"]) is list
                      and self.index < len(item["values"]) <= 8)
                current = 0
                for value in item["values"]:
                    current = self.value(value, site, current)
                self.observed, self.arity = True, len(item["values"])
                _need(self.prior_arity in (None, self.arity))
            elif op in ("exit", "return"):
                _need((op == "exit") == (len(self.stack) == 1) and i == len(program) - 1)
                if op == "return":
                    self.value(item["value"], site)
            else:
                self.value(item["value"], site)
                if op == "init":
                    _need(not depth and item["slot"] == self.slots)
                    limit(self.slots < 32)
                    self.slots += 1
                else:
                    _need(op == "set")
                self.slot(item)
            _need(not self.observed or i == len(program) - 1)
        return start


def _value(term, env, row):
    if term["op"] == "invoke":
        args = [_value(item, env, row) for item in term["arguments"]]
        value = _resolve(term["body"], row, None, args)
        _need(value is not None, "optional helper can fall through")
        return value
    if term["op"] == "read":
        return env[term["slot"]]
    return term["source"] if term["op"] == "pick" else -1


def _some(origin, row):
    return origin >= 0 and bool(row & (1 << origin))


def _test(test, env, row):
    op = test["op"]
    if op == "not":
        return not _test(test["term"], env, row)
    if op == "and":
        return _test(test["left"], env, row) and _test(test["right"], env, row)
    if op == "or":
        return _test(test["left"], env, row) or _test(test["right"], env, row)
    return _some(env[test["slot"]], row) == (op == "some")


def steps(program, row, env):
    """Walk the selected arms. The consumer updates the shared origin slots."""
    pending = list(reversed(program))
    while pending:
        step = pending.pop()
        op = step["op"]
        if op == "if":
            branch = "yes" if _test(step["test"], env, row) else "no"
            pending.extend(reversed(step[branch]))
        else:
            yield step
            if op in ("exit", "observe", "return"):
                break


def _resolve(program, row, index, args=()):
    env = dict(enumerate(args))
    for step in steps(program, row, env):
        op = step["op"]
        if op == "exit":
            break
        if op == "prior":
            continue
        if op == "observe":
            values = [_value(v, env, row) for v in step["values"]]
            return values if index is None else values[index]
        elif op == "return":
            return _value(step["value"], env, row)
        else:
            env[step["slot"]] = _value(step["value"], env, row)
    return None


def replay(f, file, lang):
    _need(lang in _LANGUAGES)
    bind({k:f[k] for k in ("provider", "argument", "helpers", "callers", "inputs") if k in f})
    if "callers" in f or "inputs" in f:
        from .optional_callers import replay as caller_replay
        return caller_replay(f, file)
    proof = _Proof(file, f)
    proof.block(f["program"], f["scope"])
    _need(proof.observed, "unreachable optional observation")
    reached, missing, origins = [], [], []
    for row in range(1 << len(proof.providers)):
        origin = _resolve(f["program"], row, proof.index)
        if origin is not None:
            reached.append(row)
            origins.append(origin)
            if not _some(origin, row):
                missing.append(row)
    _need(reached, "no reaching optional-value row")
    return dict(comparison="present" if missing else "absent", providerSites=proof.providers,
                reachedRows=reached, missingRows=missing, selectedOrigins=origins,
                reachedCount=len(reached), missingCount=len(missing),
                **(dict(calls=proof.calls) if proof.mode else {}))


def _notes(policy):
    notes = _NOTES[:]
    if "helpers" in policy:
        notes.append("direct helpers in the supplied scope project optional arguments and return normally")
    if "callers" in policy:
        notes.append("only direct caller routes within the supplied scope, previous by-value invocations return normally")
    if "inputs" in policy:
        notes.append("independent optional entry parameters precede provider sites in each route")
    return notes


def describe(flow, file, node, unit, *, contract):
    try:
        f = dict(kind="optional-value", status="solved", complete=True, reasons=[],
                 assumptions=_notes(contract), site=_at(file, node), scope=_at(file, unit.node), **contract)
        if "callers" in contract or "inputs" in contract:
            from .optional_callers import lower
            f["routes"] = lower(flow, file, node, unit, contract)
        else:
            body = Lower(flow, file, node, unit, contract)
            f["program"] = body.block(body.rows)
        f.update(replay(f, file, unit.lang))
        f["evidenceTag"] = digest(f)
        return f
    except (Exhausted, IndexLimit, RecursionError):
        return dict(unknown("optional value analysis limit exceeded"), status="exhausted")
    except (_Unknown, Unresolved, Unsupported) as exc:
        return unknown(str(exc) or "unresolved optional value")


def verified(f, side, path):
    site = f["site"]
    _need(site["line"] == side["line"] and site["byteOffset"] == side["byteOffset"]
          and f["assumptions"] == _notes(f)
          and f["evidenceTag"] == digest({k:v for k,v in f.items() if k != "evidenceTag"}))
    result = replay(f, path, side["language"])
    _need(digest(result) == digest({k:f[k] for k in result}))
    return result


def check(f, side, path):
    if f.get("comparison") == "present":
        return "possible-empty-argument", None
    try:
        _need(verified(f, side, path)["comparison"] == "absent")
        return None, (f["provider"], f["argument"], f.get("helpers"), f.get("callers"), f.get("inputs"))
    except (KeyError, AttributeError, IndexError, TypeError, ValueError, RecursionError):
        return "unverified", None


def brief(f, info):
    info.update(conditional=True, comparison=f["comparison"], argument=f["argument"],
                providerLines=[s["line"] for s in f["providerSites"][:8]],
                reachedCount=f["reachedCount"], missingCount=f["missingCount"])
    if "callerPaths" in f:
        info.update(routeCount=len(f["callerPaths"]),
                    omittedSources=max(0,len(f["providerSites"])-8))
        if "callers" in f:
            info["callers"] = f["callers"]
        if "inputs" in f:
            info["inputs"] = f["inputs"]
    if f.get("helpers"):
        info.update(helpers=f["helpers"], helperSites=[
            dict(sourceFile=c["site"]["file"], line=c["site"]["line"],
                 targetFile=c["target"]["file"], targetLine=c["target"]["line"])
            for c in f["calls"][:8]], omittedHelpers=max(0, len(f["calls"]) - 8))
    if f["missingRows"]:
        row = f["missingRows"][0]
        info.update(witnessRow=row, origin=f["selectedOrigins"][f["reachedRows"].index(row)])
        if "callerPaths" in f:
            for i, route in enumerate(f["callerPaths"]):
                if route["offset"] <= row < route["offset"] + route["inputs"]:
                    info.update(witnessRoute=i, inputRow=row-route["offset"],
                                callerSites=[dict(file=c["site"]["file"], line=c["site"]["line"])
                                             for c in route["calls"]])
                    break
