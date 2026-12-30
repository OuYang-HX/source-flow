"""Differential review of synthetic, inert cross-file layout changes.

Freeze before observing. The control changes only how the two sides are
computed. Independent labels check caller positions, transfer and evidence.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(obj):
    return sha256(_encode(obj)).hexdigest()


def _engine():
    root = Path(import_module("jstring").__file__).resolve().parent
    h = sha256()
    for path in sorted(root.rglob("*.py"), key=lambda p: p.relative_to(root).as_posix()):
        code = sha256(path.read_text(encoding="utf-8").encode()).hexdigest()
        h.update(_encode([path.relative_to(root).as_posix(), code]))
    return h.hexdigest()


# Mode, requested facts, independently scored channel. The default unit
# bundle has no obligation to prove the caller's arithmetic result.
_PROFILES = {
    "structure": ("units", None, None),
    "direct": ("units", "interproc", "interproc"),
    "combined": ("units", "parameters,interproc,aliases", "interproc"),
    "scalar": ("units", "state", "state"),
    "extended": ("units", "state,callers,dependencies", "state"),
    "paired": ("paired", "state", "state"),
    "mapped": ("mapped", "state", "state"),
    "text-pair": ("paired", None, "text"),
    "text-map": ("mapped", None, "text"),
}


def _span(file, source, part, *, inside=None):
    raw, token = source.encode(), part.encode()
    region = inside.encode() if inside else raw
    _check(raw.count(region) == 1 and region.count(token) == 1, "nonunique template anchor")
    i = raw.index(region) + region.index(token)
    return dict(file=file, byteOffset=dict(start=i, end=i + len(token)), line=1 + raw.count(b"\n", 0, i))


def _project(lang, *, body="n + 2", other=5, spare=4, prefix="", moved="", member=False,
             relay=False, pair=False, absent=False, retire=False, external=False, extra=False,
             omit_view=False, renamed=False, text=None):
    """Render declarations and independent exact location records without a parser."""
    java, py = lang == "java", lang == "python"
    note = "# 网格\n" if py else "// 网格\n"
    view = "Board.java" if java else "board.py" if py else "board.ts"
    grid = "Grid.java" if java else "grid.py" if py else "grid.js"
    peer = "Insets.java" if java else "insets.py" if py else "insets.js"
    leaf = "Scale.java" if java else "scale.py" if py else "scale.js"
    files = {}

    def function(name, args, expression, *, string=False):
        typ = "String" if string else "int"
        header = f"def {name}({args}):" if py else (
            f"static {typ} {name}({'int ' if args else ''}{args})" if java else f"function {name}({args})")
        if isinstance(expression, tuple):
            gate, yes, no = expression
            body = (f"    if n < {gate}:\n        return {yes}\n    return {no}" if py else
                    f"if (n < {gate}) {{ return {yes}; }} return {no};")
        else:
            body = f"    return {expression}" if py else f"return {expression};"
        return header + "\n" + body if py else header + " { " + body + " }"

    def module(owner, functions, dep=""):
        if py:
            return dep + "\n\n".join(functions) + "\n"
        if java:
            return "class " + owner + " {\n    " + "\n    ".join(functions) + "\n}\n"
        return dep + "".join("export " + f + "\n" for f in functions)

    if text is not None:
        expr = "Grid.TONE" if java else "TONE"
        dep = "from grid import TONE\n" if py else "" if java else 'import { TONE } from "./grid.js";\n'
        token = json.dumps(text)
        files[grid] = (f"TONE = {token}\n" if py else
                       f"class Grid {{ static final String TONE = {token}; }}\n" if java else
                       f"export const TONE = {token};\n")
        literal = _span(grid, files[grid], token)
        calls = []
    else:
        expr = "Grid.lift(6)" if java else "lift(6)"
        dep = "from grid import lift\n" if py else "" if java else 'import { lift } from "./grid.js";\n'
        args = "width" if renamed else "n"
        detail = ""
        if relay:
            detail = "from scale import adjust\n" if py else "" if java else 'import { adjust } from "./scale.js";\n'
            final = function("adjust", "n", body)
            files[leaf] = module("Scale", [final])
            body = "Scale.adjust(n)" if java else "adjust(n)"
        target = function("move" if retire else "lift", args, body)
        members = [function("columns", "", spare), target]
        if member:
            members.append(function("margin", "", 3))
        files[grid] = (note if prefix else "") + module("Grid", members, detail)
        calls = [_span(grid, files[grid], target)]
        if relay:
            calls.append(dict(_span(leaf, files[leaf], final), site=_span(grid, files[grid], body)))
        literal = None
    files[peer] = module("Insets", [function("lift", "n", f"n + {other}")])
    second = "Grid.lift(4)" if java else "lift(4)"
    caller = function("arrange", "", expr + (" + " + second if pair else ""), string=text is not None)
    files[view] = (note if moved else "") + module("Board", [caller], dep)
    anchor = _span(view, files[view], expr, inside=caller)
    if calls:
        calls[0]["site"] = anchor
        if pair:
            calls.append(dict(calls[0], site=_span(view, files[view], second)))
    if absent:
        del files[grid]
    if extra:
        path = "Extra.java" if java else "extra.py" if py else "extra.js"
        files[path] = module("Extra", [function("lift", "n", "n + 7")])
    if external:
        if py:
            files["Overlay.java"] = "class Overlay { static int row() { return " + str(external) + "; } }\n"
        else:
            files["overlay.py"] = f"def row(): return {external}\n"
    focus = dict(unit=_span(view, files[view], caller), expr=anchor, calls=calls, literal=literal)
    if omit_view:
        del files[view]
        focus = None
    return dict(sorted(files.items())), focus


def _edits():
    # Source substitutions and the expected classroom values are supplied
    # separately. Lists name both call results when there are two sites.
    yield "body", {}, dict(body="n + 3"), 8, 9, "value", "focus"
    yield "rewrite", {}, dict(body="2 + n"), 8, 8, "proof", "focus"
    yield "constant", dict(body="8"), dict(body="9"), 8, 9, "value", "focus"
    old = dict(body=(7, "n + 2", "n + 4"))
    yield "guard", old, dict(body=(6, "n + 2", "n + 4")), 8, 10, "value", "focus"
    yield "branch", old, dict(body=(7, "n + 1", "n + 4")), 8, 7, "value", "focus"
    yield "other-arm", old, dict(body=(7, "n + 2", "n + 3")), 8, 8, "proof", "focus"
    yield "chain", dict(relay=True), dict(relay=True, body="n + 3"), 8, 9, "value", "focus"
    yield "chain-equal", dict(relay=True), dict(relay=True, body="2 + n"), 8, 8, "proof", "focus"
    yield "chain-peer", dict(relay=True), dict(relay=True, other=7), 8, 8, "stable", "focus"
    yield "two", dict(pair=True), dict(pair=True, body="n + 3"), [8, 6], [9, 7], "value", "focus"
    yield "two-peer", dict(pair=True), dict(pair=True, other=9), [8, 6], [8, 6], "stable", "focus"
    yield "same-name", {}, dict(other=9), 8, 8, "stable", "may"
    yield "same-file", {}, dict(spare=3), 8, 8, "stable", "may"
    yield "move-target", {}, dict(spare=1234), 8, 8, "stable", "focus"
    yield "target-lines", {}, dict(prefix=True), 8, 8, "stable", "all"
    yield "caller-lines", {}, dict(moved=True), 8, 8, "stable", "all"
    yield "signature", {}, dict(body="width + 2", renamed=True), 8, 8, "proof", "all"
    yield "new-member", {}, dict(member=True), 8, 8, "stable", "all"
    yield "new-file", {}, dict(extra=True), 8, 8, "stable", "all"
    yield "lost-file", dict(extra=True), {}, 8, 8, "stable", "all"
    yield "new-target", dict(absent=True), {}, None, 8, "unknown", "all"
    yield "lost-target", {}, dict(absent=True), 8, None, "unknown", "all"
    yield "renamed-target", {}, dict(retire=True), 8, None, "unknown", "all"
    yield "open-call", {}, dict(body="gap(n)"), 8, None, "unknown", "focus"
    yield "open-peer", dict(body="gap(n)"), dict(body="gap(n)", other=9), None, None, "unknown", "focus"
    yield "new-view", dict(omit_view=True), {}, None, 8, "added", "all"
    yield "lost-view", {}, dict(omit_view=True), 8, None, "removed", "all"
    yield "other-language", dict(external=1), dict(external=2), 8, 8, "stable", "outside"
    yield "text", dict(text="Mint"), dict(text="Sand"), "Mint", "Sand", "value", "all"
    yield "text-peer", dict(text="Mint"), dict(text="Mint", other=9), "Mint", "Mint", "stable", "all"
    yield "text-lost", dict(text="Mint"), dict(text="Mint", absent=True), "Mint", None, "unknown", "all"


def _side(anchor, value, mode, channel):
    if anchor is None:
        return None
    unit = mode == "units"
    loc = anchor["unit" if unit else "expr"]
    if value is None or channel in (None, "text"):
        return dict(**loc, value=value, calls=[], literal=anchor["literal"] if value is not None else None)
    values = value if type(value) is list else [value]
    if not unit:
        values = values[:1]
    events = anchor["calls"]
    if not unit and type(value) is list:
        events = events[:1]
    result = sum(values) if channel == "state" else values
    return dict(**loc, value=result, calls=events, literal=None)


def _fallback(profile, policy, present):
    mode, _, channel = _PROFILES[profile]
    if policy == "outside":
        return "other-group"
    if policy == "all" or mode != "units" or profile == "extended":
        return "all" if present or mode == "units" else "empty"
    if channel is None:
        return "measure"
    return "focus" if policy == "focus" or channel == "state" else "measure"


def freeze():
    inputs, labels = [], []
    for lang in ("java", "python", "ts-js"):
        for name, left, right, a, b, decision, policy in _edits():
            old, x = _project(lang, **left)
            new, y = _project(lang, **right)
            _check(old != new, "unchanged pair")
            for profile, (mode, _, channel) in _PROFILES.items():
                if (channel == "text") != ("text" in left) or (mode == "mapped" and y is None):
                    continue
                key = f"{lang}/{name}/{profile}"
                options = dict(id=key, profile=profile, before=old, after=new)
                if mode != "units":
                    options["selection"] = [d and d["expr"] for d in (x, y)]
                inputs.append(options)
                labels.append(dict(id=key, before=_side(x, a, mode, channel), after=_side(y, b, mode, channel),
                                   decision=decision, policy=_fallback(profile, policy, bool(y)),
                                   changed=sorted(p for p in old.keys() | new.keys() if old.get(p) != new.get(p))))
    _check(len({x["id"] for x in inputs}) == len(inputs), "duplicate edit id")
    return inputs, labels


def _records(position, source):
    if not position:
        return []
    file, loc = position["file"], position["byteOffset"]
    text = source[file][loc["start"]:loc["end"]].decode()
    site = dict(text=text, range=dict(byteOffset=loc))
    return [dict(**site, file=file, ruleId="spacing", metaVariables={"single": {"P": site}})]


def _prepare(query):
    mode, facts, _ = _PROFILES[query["profile"]]
    old, new = ({k: v.encode() for k, v in query[side].items()} for side in ("before", "after"))
    options = dict(facts=facts, include_values=True)
    if mode != "units":
        x, y = query["selection"]
        options.update(captures="P", after_records=_records(y, new))
        if mode == "paired":
            options["before_records"] = _records(x, old)
    return old, new, options


def _fresh(ev, sources, *, languages=None):
    return type(ev)(sources, languages=languages, explain=ev.explain)


def _full(base, head, files, changed, old, new, facts, *, before, after, units, stats, cache):
    """Control for this serial exercise only. No graph or solver crosses sides."""
    from jstring.review import ScopeIndex, _evaluate

    _check(base is not head and cache is None, "expected independent snapshots")
    for ev, sites in ((base, old), (head, new)):
        _check(all(s.facts is None and s.value is None for s in sites), "prefilled control")
        count = _evaluate(ev, sites, ScopeIndex(), facts)
        _check(count == len(sites), "incomplete recomputation")
    stats.update(beforeEvaluated=len(old), afterEvaluated=len(new), reused=0)


def _run(module, prepared, *, control, trace=False):
    before, after, options = prepared
    stats, batches = {}, []
    original = module._evaluate

    def observe(ev, sites, *args):
        batches.append([[s.file, *s.span] for s in sites if s.facts is None])
        return original(ev, sites, *args)

    with ExitStack() as context:
        if control:
            context.enter_context(patch.object(module.Evaluator, "updated", _fresh))
            context.enter_context(patch.object(module, "_evaluate_pair", _full))
        elif trace:
            context.enter_context(patch.object(module, "_evaluate", observe))
        start = perf_counter_ns()
        data = module.review(before, after, **options, stats=stats)
        ns = perf_counter_ns() - start
    if trace and not control:
        _check(len(batches) == 2, "expected base and head batches")
    return dict(report=data, stats=stats, pending=batches[-1] if batches else []), ns


def observe(inputs, rounds=0):
    """Retain first answers. Measure separately with tracing disabled."""
    _check(type(rounds) is int and 0 <= rounds <= 8 and rounds % 2 == 0, "expected even rounds in [0,8]")
    _check(digest(inputs) == digest(freeze()[0]), "input mismatch")
    module = import_module("jstring.review")
    engine = _engine()
    runs, times = [], []
    for query in inputs:
        prepared = _prepare(query)
        row = dict(id=query["id"])
        samples = dict(id=query["id"], incremental=[], full=[])
        for i in range(rounds + 1):
            order = ("incremental", "full")
            for key in order if i % 2 else reversed(order):
                try:
                    data, ns = _run(module, prepared, control=key == "full", trace=not i)
                    if i:
                        samples[key].append(ns)
                except Exception as error:
                    data = {"error": type(error).__name__}
                if not i:
                    row[key] = data
                elif _encode(data.get("report")) != _encode(row[key].get("report")) or "error" in data:
                    row["unstable"] = True
        runs.append(row)
        times.append(samples)
    _check(engine == _engine(), "engine changed")
    return (dict(inputs=digest(inputs), engine=engine, rows=runs),
            dict(engine=engine, rounds=rounds, samples=times))


def _point(item):
    span = item["byteOffset"]
    return item["file"], item["line"], span["start"], span["end"]


def _channel(side, label, key):
    """A complete numerical answer must carry the intended target and call spans."""
    expected = label["value"]
    if key == "text":
        complete = side["kind"] != "unknown" and not side["explanation"]["truncated"]
        observed = side["values"]
        if expected is not None:
            expected = [expected]
    else:
        fact = side["facts"][key]
        complete = fact["complete"] is True
        observed = fact.get("value")
    if expected is None:
        return "claimed-unknown" if complete else "deferred"
    if not complete:
        return "unresolved"
    if _encode(expected) != _encode(observed):
        return "wrong-value"
    calls = label["calls"]
    if key == "interproc":
        ok = _encode(fact["calls"]) == _encode(calls)
    elif key == "state":
        points = {(s["role"], _point(s)) for s in fact["evidence"] if s["role"] in ("call", "callee")}
        targets = {("callee", _point(edge)) for edge in calls}
        uses = {("call", _point(edge["site"])) for edge in calls}
        ok = points == targets | uses
    else:
        steps = {_point(s) for s in side["explanation"]["steps"] if "file" in s}
        ok = _point(label["literal"]) in steps
    return "exact" if ok else "wrong-evidence"


def _focus(report, label, profile):
    mode, _, key = _PROFILES[profile]
    identity = label["after"] or label["before"]
    rule = "function" if mode == "units" else "spacing"
    item, = [r for r in report["items"] if r["file"] == identity["file"] and r["ruleId"] == rule]
    _check(report["changedFiles"] == label["changed"], "wrong changed files")
    decisions = []
    for name in ("before", "after"):
        target = label[name]
        _check((name in item) == bool(target), "wrong side")
        if target:
            side = item[name]
            _check(_point(dict(side, file=item["file"])) == _point(target), "wrong selection")
            if key:
                decisions.append(_channel(side, target, key))
    status, flag = item["status"], item["needsReview"]
    _check(flag is (status != "unchanged"), "inconsistent review flag")
    if not key:
        return "structure", status
    decision = label["decision"]
    if decision != "stable" and not flag:
        return "silent", status
    if decision in ("added", "removed") and status != decision:
        return "wrong-presence", status
    for error in ("claimed-unknown", "wrong-value", "wrong-evidence", "unresolved"):
        if error in decisions:
            return error, status
    if decision == "unknown":
        return ("deferred" if status == "unresolved" else "wrong-defer"), status
    if decision == "stable" and flag:
        return "extra-review", status
    if decision in ("value", "proof") and status != "impacted":
        return "conservative", status
    return "exact", status


def _work(row, y):
    left, right = row["incremental"], row["full"]
    stats, base = left["stats"], right["stats"]
    head = base["afterEvaluated"]
    pending = left["pending"]
    if (stats["beforeEvaluated"] != base["beforeEvaluated"] or stats["afterEvaluated"] != len(pending)
            or head != len(pending) + stats["reused"]):
        return "count-error", False
    mode = "empty" if not head else "full" if head == len(pending) else "partial" if pending else "none"
    if y["after"] is not None:
        file, _, start, end = _point(y["after"])
        focus = [file, start, end] in pending
    else:
        focus = False
    return mode, focus


def score(labels, answers):
    questions, expected = freeze()
    _check(digest(labels) == digest(expected) and digest(questions) == answers["inputs"], "registration mismatch")
    _check([r["id"] for r in answers["rows"]] == [y["id"] for y in labels], "missing or extra answers")
    counts, groups, fallbacks, work, decisions = (Counter() for _ in range(5))
    rows = []
    for y, row in zip(labels, answers["rows"], strict=True):
        profile = y["id"].split("/")[-1]
        try:
            full, inc = row["full"]["report"], row["incremental"]["report"]
            same = _encode(full) == _encode(inc)
            mode, refreshed = _work(row, y)
            policy = y["policy"]
            correct = (mode != "count-error" and (policy == "measure" or
                       policy == "all" and mode == "full" or policy == "empty" and mode == "empty" or
                       policy == "focus" and refreshed or policy == "other-group" and not refreshed))
            for name, data in row["incremental"]["stats"].items():
                if name in ("beforeEvaluated", "afterEvaluated", "reused"):
                    work[name] += data
            counts["equal" if same else "different"] += 1
            counts["policy-ok" if correct else "policy-miss"] += 1
            if row.get("unstable"):
                counts["unstable"] += 1
            fallbacks[profile + "/" + mode] += 1
            groups[policy + "/" + mode] += 1
            outcome, status = _focus(inc, y, profile)
            reference = _focus(full, y, profile)[0] if not same else outcome
            decisions[outcome] += 1
            rows.append(dict(id=y["id"], equivalent=same, fallback=mode, refreshed=refreshed,
                             policy=correct, outcome=outcome, reference=reference, status=status))
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            counts["unscored"] += 1
            rows.append(dict(id=y["id"], outcome="unscored"))
    return dict(engine=answers["engine"], total=len(labels), comparison=counts, requests=decisions,
                rechecks=work, profiles=fallbacks, policies=groups, rows=rows)


def timing(observations):
    n = observations["rounds"]
    if not n:
        return {}
    totals = defaultdict(lambda: [0] * n)
    for sample in observations["samples"]:
        for key in ("incremental", "full"):
            _check(len(sample[key]) == n, "missing timing sample")
            for i, ns in enumerate(sample[key]):
                totals[key][i] += ns
    return {name: dict(roundNs=series, medianMs=round(median(series)/1e6, 3))
            for name, series in totals.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "observe", "score"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--rounds", type=int, default=0)
    args = parser.parse_args()
    root = args.directory

    def save(name, obj):
        with (root / (name + ".json")).open("xb") as out:
            out.write(_encode(obj))
        return digest(obj)

    def load(name):
        return json.loads((root / (name + ".json")).read_bytes())

    if args.stage == "freeze":
        root.mkdir(exist_ok=True)
        inputs, labels = freeze()
        result = dict(inputs=save("inputs", inputs), labels=save("labels", labels), total=len(labels),
                      policies=Counter(y["policy"] for y in labels), decisions=Counter(y["decision"] for y in labels))
    elif args.stage == "observe":
        data, times = observe(load("inputs"), args.rounds)
        result = dict(engine=data["engine"], responses=save("responses", data), observations=save("times", times))
    else:
        report = score(load("labels"), load("responses"))
        result = {k: v for k, v in report.items() if k != "rows"}
        result.update(score=save("score", report), timing=timing(load("times")))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
