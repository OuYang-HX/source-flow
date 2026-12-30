"""Direct Boolean algebra on hand-written plans. Never execute source strings."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


INPUTS = "dee3e197a64f96295abb8d37e6c044067ca8f9a6449b5f9c17d486b851c9835f"
LABELS = "8ad14d5b94b70fd89ab4fc93a5b82cd2e546a6af3eb87680f57e320c5bb19524"
BASE = "fa453ddea15db7eacdaf96df4e79ebc1a48188e529017a5105bca51a29480e6f"
_OUTCOMES = ("passed", "stopped", "skipped", "earlierStop", "returned", "bypassed")
_PARAMS = ("ink", "grid", "frame", "shade", "border", "light", "line", "fill", "dot")
_ASSUMPTIONS = {
    "py": ["Python 3.13 with built-in __debug__ and AssertionError",
           "all actual arguments are built-in bool values", "disabled mode omits assertions as with -O"],
    "java": ["Java SE 21 after class initialization", "all actual arguments are primitive booleans",
             "one assertion status for the declaring class"],
}
_COMMON = ["ordinary evaluation and AssertionError construction", "stop means leaving this function at failure"]

# The last column implements each truth table independently of parsing and
# of the analyzer's operators. All operands of the modeled formulas are Boolean.
_FORMULAS = {
    "on": ("true", "True", lambda e: True),
    "off": ("false", "False", lambda e: False),
    "a": ("ink", "ink", lambda e: e["ink"]),
    "b": ("grid", "grid", lambda e: e["grid"]),
    "c": ("frame", "frame", lambda e: e["frame"]),
    "p": ("tone", "tone", lambda e: e["tone"]),
    "na": ("!ink", "not ink", lambda e: not e["ink"]),
    "np": ("!tone", "not tone", lambda e: not e["tone"]),
    "both": ("ink && grid", "ink and grid", lambda e: all((e["ink"], e["grid"]))),
    "either": ("ink || grid", "ink or grid", lambda e: any((e["ink"], e["grid"]))),
    "eq": ("ink == grid", "ink == grid", lambda e: e["ink"] == e["grid"]),
    "ne": ("ink != grid", "ink != grid", lambda e: e["ink"] ^ e["grid"]),
    "linked": ("!ink || grid", "not ink or grid", lambda e: e["ink"] <= e["grid"]),
    "always": ("(ink || !ink)", "(ink or not ink)", lambda e: True),
    "never": ("ink && !ink", "ink and not ink", lambda e: False),
    "mix": ("(ink && !grid) || frame", "(ink and not grid) or frame",
            lambda e: e["frame"] or e["ink"] > e["grid"]),
    "mirror": ("tone == ink", "tone == ink", lambda e: e["tone"] == e["ink"]),
    "joined": ("tone && frame", "tone and frame", lambda e: all((e["tone"], e["frame"]))),
    "last": ("fill != ink", "fill != ink", lambda e: e["fill"] ^ e["ink"]),
}


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _args(row, count):
    return [bool(row & (1 << i)) for i in range(count)]


def _plans():
    # Emit independent algebra plans. An operation is a branch, a returning
    # transfer, a local write, an earlier assertion or the selected assertion.
    for test in ("on", "off"):
        yield 0, (("target", test),)
    for test in ("a", "na", "both", "either", "eq", "ne", "linked", "always", "never", "mix"):
        yield 3, (("target", test),)
    for guard in ("a", "both", "ne", "mix"):
        for test in ("a", "eq", "linked"):
            yield 3, (("if", guard, ("return",), ()), ("target", test))
            yield 3, (("if", guard, (("target", test),), ()),)
            yield 3, (("assert", guard), ("target", test))
            yield 3, (("assert", guard), ("if", "c", ("return",), ()), ("target", test))
    for test in ("p", "np", "mirror", "joined"):
        yield 3, (("let", "a"), ("if", "b", (("set", "np"),), (("set", "c"),)), ("target", test))
        yield 3, (("let", "eq"), ("if", "p", (("ink", "na"),), ()), ("target", test))
        yield 3, (("let", "either"), ("assert", "p"), ("set", "np"), ("target", test))
        yield 3, (("let", "a"), ("if", "p", (("assert", "b"),), (("assert", "c"),)),
                  ("if", "b", (("target", test),), ("return",)))
    yield 3, (("assert", "off"), ("target", "on"))
    yield 3, (("if", "never", (("target", "a"),), ("return",)),)
    yield 3, (("if", "a", (("if", "na", (("target", "b"),), ()),), ()),)
    yield 3, (("if", "a", ("return",), (("if", "b", (("target", "c"),), ()),)),)
    yield 3, (("assert", "a"), ("if", "na", (("assert", "b"),), ()), ("target", "a"))
    yield 3, (("assert", "a"), ("assert", "na"), ("target", "c"))
    yield 8, (("if", "a", ("return",), ()), ("assert", "mix"), ("target", "last"))


def _place(file, buf, start, end):
    return dict(file=file, line=1 + buf.count(b"\n", 0, start), byteOffset=dict(start=start, end=end))


def _render(ext, count, plan, *, detail=False, comparison=False):
    py = ext == "py"
    file = "Canvas." + ext
    params = _PARAMS[:count]
    head = ("# 画板\ndef draw(" if py else "// 画板\nclass Canvas {\nstatic void draw(")
    buf = bytearray(head.encode())
    formals, sites = [], {}
    for name in params:
        if formals:
            buf.extend(b", ")
        if not py:
            buf.extend(b"boolean ")
        start = len(buf)
        buf.extend(name.encode())
        formals.append(_place(file, buf, start, len(buf)))
    buf.extend(b"):\n" if py else b") {\n")
    end = "" if py else ";"

    def emit(steps, depth, path):
        indent = "    " * depth
        for index, item in enumerate(steps):
            key = path + (index,)
            buf.extend(indent.encode())
            first = len(buf)
            if item == "return":
                buf.extend(("return" + end + "\n").encode())
                sites[key] = _place(file, buf, first, len(buf) - 1)
                continue
            kind = item[0]
            expr = _FORMULAS[item[1]][int(py)]
            if kind == "if":
                guard = expr if py else "(" + expr + ")"
                buf.extend(("if " + guard + (":\n" if py else " {\n")).encode())
                sites[key] = _place(file, buf, first + 3, first + 3 + len(guard))
                emit(item[2], depth + 1, key + (True,))
                if item[3]:
                    buf.extend((indent + ("else:\n" if py else "} else {\n")).encode())
                    emit(item[3], depth + 1, key + (False,))
                if not py:
                    buf.extend((indent + "}\n").encode())
            elif kind in {"target", "assert"}:
                if comparison:
                    guard = expr if kind == "target" else ("not (" if py else "!(") + expr + ")"
                    test = guard if py else "(" + guard + ")"
                    buf.extend(("if " + test + (":\n" + indent + "    return\n" if py else " { return; }\n")).encode())
                    sites[key] = _place(file, buf, first + 3, first + 3 + len(test))
                else:
                    suffix = (', "tone"' if py else ' : "tone"') if detail else ""
                    buf.extend(("assert " + expr + suffix + end + "\n").encode())
                    sites[key] = _place(file, buf, first, len(buf) - 1)
                if kind == "target":
                    sites["target"] = sites[key]
                    offset = first + 3 if comparison else first + 7
                    sites["test"] = _place(file, buf, offset, offset + len(test if comparison else expr))
            else:
                prefix = "boolean " if kind == "let" and not py else ""
                dest = "ink" if kind == "ink" else "tone"
                buf.extend((prefix + dest + " = " + expr + end + "\n").encode())
                sites[key] = _place(file, buf, first, len(buf) - 1)

    emit(plan, 1, ())
    if not py:
        buf.extend(b"}\n}\n")
    return buf.decode(), formals, sites


def _one(plan, sites, arguments, enabled):
    env = dict(zip(_PARAMS, arguments))
    trace = []

    def play(steps, path):
        for index, item in enumerate(steps):
            key = path + (index,)
            site = sites[key]
            if item == "return":
                trace.append(dict(**site, kind="return", value=None))
                return "returned"
            kind = item[0]
            check = kind in {"target", "assert"}
            value = None if check and not enabled else _FORMULAS[item[1]][2](env)
            role = "assert" if check else "condition" if kind == "if" else "write"
            trace.append(dict(**site, kind=role, value=value))
            if kind == "target":
                return "skipped" if not enabled else "passed" if value else "stopped"
            if kind == "assert":
                if enabled and not value:
                    return "earlierStop"
            elif kind == "if":
                result = play(item[2] if value else item[3], key + (value,))
                if result:
                    return result
            else:
                env["ink" if kind == "ink" else "tone"] = value
        return None

    return play(plan, ()) or "bypassed", trace


def _mode(plan, sites, count, rows, enabled):
    groups = {k: [] for k in _OUTCOMES}
    witnesses = {}
    for row in sorted(rows):
        args = _args(row, count)
        result, steps = _one(plan, sites, args, enabled)
        groups[result].append(row)
        witnesses.setdefault(result, dict(outcome=result, arguments=args, path=steps))
    counts = {k: len(v) for k, v in groups.items()}
    checked = counts["passed"] + counts["stopped"]
    reached = checked + counts["skipped"]
    verdict = ("unreachable" if not reached else "skipped" if not enabled else
               "mixed" if groups["passed"] and groups["stopped"] else
               "always-pass" if groups["passed"] else "always-stop")
    return dict(verdict=verdict, reached=reached, checked=checked, counts=counts, rows=groups,
                witnesses=[witnesses[k] for k in _OUTCOMES if k in witnesses])


def _modeled(ext):
    for i, (count, plan) in enumerate(_plans()):
        source, params, sites = _render(ext, count, plan, detail=bool(i % 2))
        full = 1 << count
        prior, _, previous = _render(ext, count, plan, comparison=True)
        domains = [None, (0,)] if count == 0 else [None, (5, 2, 7), (0,)] if count == 3 else [None, (255, 128, 1)]
        for subset in domains:
            rows = range(full) if subset is None else subset
            args = None if subset is None else [_args(r, count) for r in rows]
            query = dict(file=sites["target"]["file"], source=source, target=sites["target"]["byteOffset"],
                         inputs=args, policy="ordinary")
            if subset is None:
                query.update(prior=prior, equivalent=previous["test"]["byteOffset"], test=sites["test"]["byteOffset"])
            label = dict(ext=ext, comparison=subset is None, parameters=params, universe=full, inputs=len(rows),
                         domain="all-boolean-inputs" if args is None else "explicit-boolean-inputs",
                         assumptions=_ASSUMPTIONS[ext] + _COMMON, **sites["target"],
                         enabled=_mode(plan, sites, count, rows, True), disabled=_mode(plan, sites, count, rows, False))
            yield query, label


def _controls(ext):
    py = ext == "py"
    source, _, sites = _render(ext, 1, (("target", "a"),))
    base = dict(source=source, file=sites["target"]["file"], target=sites["target"]["byteOffset"],
                policy="ordinary", inputs=None)
    for policy in ("stale", "wrong-file", "mapping", "non-tuple"):
        yield dict(base, inputs=[[True]], policy=policy), "contract"
    for rows in ([], [[1]], [[None]], [[True, False]], [[]], [[False], [False]], [[True]] * 257):
        yield dict(base, inputs=rows), "rows"
    yield dict(base, target=sites["test"]["byteOffset"]), "partial-selection"
    for count, plan, name in (
        (9, (("target", "a"),), "parameter-limit"),
        (1, (("ink", "na"),) * 130 + (("target", "a"),), "graph-limit"),
        (1, (("ink", "na"),) * 100 + (("target", "a"),), "evidence-limit"),
    ):
        raw, _, marks = _render(ext, count, plan)
        yield dict(base, source=raw, target=marks["target"]["byteOffset"]), name
    before = (("while ink:\n        return\n    ", "loop"),
              ("if tone():\n        return\n    ", "call"),
              ("assert ink, tone()\n    ", "earlier-message")) if py else (
              ("while (ink) { return; }\n    ", "loop"),
              ("if (tone()) { return; }\n    ", "call"),
              ("assert ink : tone();\n    ", "earlier-message"))
    tests = (("tone()", "call-test"), ("unknown", "missing"),
             ("False and tone()" if py else "false && tone()", "skipped-call"),
             ("ink, tone()" if py else "ink : tone()", "message"),
             ("(ink := True)" if py else "(ink = true)", "side-effect"),
             ("ink or 0" if py else "ink || trueValue", "unproven-boolean"))
    variants = [(source.replace("assert", pre + "assert"), why) for pre, why in before]
    variants.extend((source.replace("assert ink", "assert " + expr), why) for expr, why in tests)
    variants.append((" " * 17000 + source, "source-limit"))
    if py:
        variants += [(source.replace("(ink)", "(ink=False)"), "default"),
                     (source.replace("assert ink", "assert (ink, False)"), "tuple"),
                     (source.replace("assert ink", "assert __debug__"), "debug"),
                     (source.replace("def draw", "@arrange\ndef draw"), "decorator"),
                     (source.replace("ink", "AssertionError"), "reserved-name"),
                     (source.replace("assert ink", 'assert ink, f"{ink}"'), "interpolation"),
                     (source.replace("assert ink", "if ink:\n        tone = True\n    assert tone"), "unbound")]
    else:
        variants += [(source.replace("boolean ink", "Boolean ink"), "boxed"),
                     (source.replace("boolean ink", "boolean[] ink"), "array"),
                     (source.replace("assert ink;", "try { assert ink; } catch (AssertionError e) {}"), "handler"),
                     (source.replace("class Canvas", "// \\u000a\nclass Canvas"), "unicode-translation"),
                     (source.replace("assert ink;", "boolean tone;\n    assert tone;"), "unbound")]
    for text, why in variants:
        raw = text.encode()
        start = raw.rindex(b"assert ")
        end = raw.index(b"\n", start) if py else 1 + raw.index(b";", start)
        yield dict(base, source=text, target=dict(start=start, end=end)), why


def freeze():
    pairs = []
    for ext in ("java", "py"):
        pairs.extend(_modeled(ext))
        for query, why in _controls(ext):
            pairs.append((query, dict(ext=ext, boundary=why, **_place(query["file"], query["source"].encode(),
                                                                     **query["target"]))))
    _require(len({digest(x) for x, _ in pairs}) == len(pairs), "duplicate query")
    inputs, labels = [], []
    for i, (x, y) in enumerate(sorted(pairs, key=lambda p: digest(p[0])), 1):
        inputs.append(dict(id=i, **x))
        labels.append(dict(id=i, **y))
    return inputs, labels


def summary(inputs, labels):
    modeled = [x for x in labels if "enabled" in x]
    return dict(inputs=digest(inputs), labels=digest(labels), total=len(labels), modeled=len(modeled),
                sources=len({x["source"] for x in inputs}), full=sum(x["comparison"] for x in modeled),
                checks=sum(x["inputs"] for x in modeled) * 2,
                witnesses=sum(len(x[m]["witnesses"]) for x in modeled for m in ("enabled", "disabled")),
                enabled=Counter(x["enabled"]["verdict"] for x in modeled),
                disabled=Counter(x["disabled"]["verdict"] for x in modeled))


def engine_digest():
    root = Path(__file__).resolve().parents[2] / "jstring"
    result = sha256()
    for path in sorted(root.rglob("*.py")):
        content = sha256(path.read_text(encoding="utf-8").encode()).hexdigest()
        result.update(encode([path.relative_to(root).as_posix(), content]))
    return result.hexdigest()


def _read(query, baseline):
    from jstring import Inspector

    if baseline and "prior" not in query:
        return dict(missing="outside-comparison")
    file, policy = query["file"], query["policy"]
    snapshot = {file: query["source"]}
    view = Inspector(snapshot)
    ev = view.evaluator
    node = ev.exact_node(file, **query["target"])
    if node is None:
        if ev.root_of(file) is None and ev.source_error(file) == "unsupported Java Unicode escape":
            return dict(missing="source-rejected")
        return dict(missing="parse-gap" if ev.root_of(file) is None else "no-exact-node")
    if baseline:
        prior = Inspector({file: query["prior"]})
        start = perf_counter_ns()
        original = view.at(file, **query["test"], facts="guards")["facts"]["guards"]
        paired = prior.at(file, **query["equivalent"], facts="guards")["facts"]["guards"]
        return dict(direct=original, paired=paired, elapsed=perf_counter_ns() - start)

    from jstring.assertion_paths import AssertionContract, describe
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    unit = view._unit(enclosing(node), ev.language_of(file))
    req = None
    if query["inputs"] is not None:
        rows = tuple(map(tuple, query["inputs"]))
        if policy == "non-tuple":
            rows = list(rows)
        anchor = Inspector(snapshot).evaluator.exact_node(file, **query["target"]) if policy == "stale" else node
        req = AssertionContract("Other." + file.split(".")[-1] if policy == "wrong-file" else file, anchor, rows)
        if policy == "mapping":
            req = {"inputs": query["inputs"]}
    start = perf_counter_ns()
    fact = describe(flow, file, node, unit, contract=req)
    row = dict(elapsed=perf_counter_ns() - start, fact=json.loads(encode(fact)))
    try:
        row["repeat"] = json.loads(encode(describe(flow, file, node, unit, contract=req)))
    except Exception as exc:
        row["repeatError"] = type(exc).__name__
    return row


def predict(inputs, baseline):
    _require(digest(inputs) == INPUTS, "input mismatch")
    engine = engine_digest()
    _require(not baseline or engine == BASE, "baseline mismatch")
    start = perf_counter_ns()
    rows, elapsed = [], []
    for q in inputs:
        try:
            row = _read(q, baseline)
        except Exception as exc:
            row = dict(error=type(exc).__name__)
        if "elapsed" in row:
            elapsed.append(row.pop("elapsed"))
        rows.append(dict(id=q["id"], **row))
    return (dict(rows=rows, inputs=INPUTS, engine=engine, baseline=baseline),
            dict(wallNs=perf_counter_ns() - start, calls=len(elapsed), firstNs=sum(elapsed)))


def _old(label, fact):
    if not fact["complete"]:
        return "unresolved"
    enabled = label["enabled"]
    expected = {"true": enabled["counts"]["passed"], "false": enabled["counts"]["stopped"],
                "excluded": label["inputs"] - enabled["reached"]}
    return "correct" if encode(fact["counts"]) == encode(expected) else "wrong-counts"


def _check(label, row):
    fact = row["fact"]
    if encode(fact) != encode(row.get("repeat")):
        return "unstable"
    if fact["kind"] != "assertion-paths":
        return "schema"
    if any(encode(fact[k]) != encode(label[k]) for k in ("byteOffset", "line")):
        return "wrong-selection"
    if fact["complete"] is False:
        clear = (fact["domain"] == "unknown" and fact["inputs"] is fact["universe"] is None
                 and fact["assumptions"] == fact["parameters"] == [] and fact["reasons"]
                 and type(fact["reasons"]) is list and all(type(s) is str and s for s in fact["reasons"]))
        for name in ("enabled", "disabled"):
            mode = fact[name]
            clear = (clear and mode["verdict"] == "unknown" and mode["reached"] is mode["checked"] is None
                     and mode["witnesses"] == [] and mode["counts"] == mode["rows"] == {})
        if not clear:
            return "malformed-unknown"
        return "correct" if "boundary" in label else "unresolved"
    if "boundary" in label:
        return "overclaim"
    if fact["complete"] is not True or fact["reasons"] != []:
        return "schema"
    for key in ("domain", "parameters", "inputs", "universe", "assumptions"):
        if encode(fact[key]) != encode(label[key]):
            return "wrong-" + key
    for name in ("enabled", "disabled"):
        for key in ("verdict", "reached", "checked", "counts", "rows", "witnesses"):
            if encode(fact[name][key]) != encode(label[name][key]):
                return "wrong-" + name + "-" + key
    return "correct"


def score(labels, predictions):
    _require(digest(labels) == LABELS and predictions["inputs"] == INPUTS, "registration mismatch")
    rows, old = predictions["rows"], predictions["baseline"]
    _require([r["id"] for r in rows] == [y["id"] for y in labels], "row mismatch")
    methods = ("direct", "paired") if old else ("fact",)
    result = {}
    for method in methods:
        counts, comparison, groups, misses = Counter(), Counter(), Counter(), []
        for label, row in zip(labels, rows):
            try:
                if old and not label.get("comparison"):
                    outcome = "outside-comparison"
                elif method not in row:
                    outcome = row.get("missing", "exception")
                else:
                    outcome = _old(label, row[method]) if old else _check(label, row)
            except (KeyError, ValueError, TypeError, IndexError):
                outcome = "schema"
            counts[outcome] += 1
            category = label["boundary"] if "boundary" in label else label["enabled"]["verdict"]
            groups["/".join((label["ext"], category, outcome))] += 1
            if label.get("comparison"):
                comparison[outcome] += 1
            if outcome not in {"correct", "outside-comparison"}:
                misses.append([label["id"], outcome])
        result[method] = dict(outcomes=counts, comparison=comparison, groups=groups, misses=misses)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    for stage, paths in (("freeze", ("inputs", "labels")), ("predict", ("inputs", "responses")),
                         ("score", ("labels", "responses", "out"))):
        command = commands.add_parser(stage)
        for field in paths:
            command.add_argument("--" + field, type=Path, required=True)
        if stage == "predict":
            command.add_argument("--baseline", action="store_true")
    args = parser.parse_args()

    def save(path, data):
        with path.open("xb") as f:
            f.write(encode(data))

    if args.stage == "freeze":
        inputs, labels = freeze()
        _require((digest(inputs), digest(labels)) == (INPUTS, LABELS), "generator drift")
        save(args.inputs, inputs)
        save(args.labels, labels)
        report = summary(inputs, labels)
    elif args.stage == "predict":
        predictions, timing = predict(json.loads(args.inputs.read_bytes()), args.baseline)
        save(args.responses, predictions)
        report = dict(responses=digest(predictions), engine=predictions["engine"], **timing)
    else:
        result = score(json.loads(args.labels.read_bytes()), json.loads(args.responses.read_bytes()))
        save(args.out, result)
        report = {name: r["outcomes"] for name, r in result.items()}
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
