"""Independent, inert drawing calls. Labels come from positional plans and byte construction."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from time import perf_counter_ns

from .public_python_bindings import engine_digest
from .public_sql_lint import _digest, _save


BASELINE = "1b7f630421b380c75adb90bf5479c019b67be405299dbe5751c729703144f8a9"
INPUTS = "e3da011f1c405197c9747c8e59129ba556beb5a18cbd6568a00fa336ba0a6ce4"
LABELS = "f42c13ca5dac94558fc8190e34132c418c9599283a081a45823c1dcc7cb0e0cd"
FACT = "argument_slots"
_LANGS = {"javascript": "js", "typescript": "ts", "tsx": "tsx", "arkts": "ets"}
_NAMES = ("column", "row", "shade", "height", "padding")
_KINDS = dict(p="positional", o="optional", d="default", r="rest")
# Formal word, written items, required unwrapped slot indices, minimum and maximum.
# A tuple in a written item is one array spread. Its length comes from the
# model below and never from parsing the generated source.
_COMMON = (
    ("plain", "pp", (2, 7), (0, 1), 2, 2),
    ("single", "pp", (2,), (1,), 1, 2),
    ("extra", "pp", (2, 7, 8), (), 0, 2),
    ("wide-budget", "p", (2, 7), (0,), 1, None),
    ("zero", "", (), (), 0, 0),
    ("short-budget", "p", (3,), (), 2, None),
    ("default", "pd", (3,), (0,), 1, 2),
    ("require-default", "pd", (3,), (1,), 1, 2),
    ("explicit-default", "pd", (3, 9), (1,), 1, 2),
    ("rest-empty", "pr", (5,), (0,), 1, None),
    ("rest-values", "pr", (5, 7, 9), (0,), 1, 3),
    ("rest-empty-all", "r", (), (), 0, 1),
    ("rest-spread", "pr", (5, (7, 9)), (0,), 1, 2),
    ("rest-series", "r", ((1, 2, 3),), (), 3, 3),
    ("nested", "r", ((1, (2, 3), 4),), (), 4, 4),
    ("stored", "r", ("vector",), (), 2, None),
    ("stored-before", "pr", (5, "vector"), (0,), 3, 3),
    ("opaque-input", "p", ("input",), (0,), 1, 1),
    ("opaque-count", "pp", ("input",), (0,), 2, 2),
    ("local", "p", ("constant",), (0,), 1, 1),
)
_ECMA = (
    ("undefined", "pd", (3, "undefined"), (1,), 2, 2),
    ("undefined-required", "pp", ("undefined", 4), (0,), 2, 2),
    ("void", "pd", (3, "void 0"), (1,), 2, 2),
    ("null", "pd", (3, "null"), (1,), 2, 2),
    ("placeholder-first", "dp", ("undefined", 6), (1,), 2, 2),
    ("leading-default", "dp", (6,), (1,), 1, 2),
    ("dynamic-default", "d", ("input",), (0,), 1, 1),
    ("lexical-undefined", "d", ("shadow",), (0,), 1, 1),
    ("spread-plain", "pp", ((5, 7),), (0, 1), 1, 2),
    ("single-packed", "pp", ("packed",), (1,), 1, 2),
    ("empty-expansion", "p", ((),), (0,), 0, 1),
    ("series", "ppp", ((4,), (), (5, 6)), (2, 0), 3, 3),
    ("wrap-around", "ppp", (1, (2, 3), 4), (1,), 1, 3),
    ("spread-default", "pdp", ((1, "undefined", 8),), (1,), 3, 3),
    ("interior-hole", "pdp", ((1, "hole", 8),), (1,), 3, 3),
    ("several-holes", "ppp", (("hole", "hole", 3),), (0, 1, 2), 3, 3),
    ("last-hole", "pd", ((4, "hole"),), (1,), 2, 2),
    ("nested-hole", "pd", ((4, ("hole",)),), (), 2, 2),
    ("duplicate-vector", "pppr", ("vector", "vector"), (0, 2), 3, 4),
    ("spread-copy", "ppp", (1, "vector"), (0, 1, 2), 3, 3),
    ("caller-value", "pp", ((2, "input"),), (1,), 1, 2),
    ("ordered-limit", "p", (tuple(range(64)),), (0,), 64, 64),
)
_TYPED = (
    ("optional", "po", (4,), (), 1, 2),
    ("require-optional", "po", (4,), (1,), 1, 2),
    ("skip-optional", "po", (4, "undefined"), (1,), 1, 2),
    ("optional-rest", "por", (4, 8, 12), (1,), 1, 3),
)
_GUARDS = ("unknown-spread", "callback", "shadow-target", "computed", "shadow-parameter",
           "overload", "mutated-vector", "unknown-nested", "unknown-element", "too-many", "member")
_ARK_OPEN = ("fixed-spread", "hole", "void", "undefined-default")


class _Text:
    def __init__(self, file, lang):
        self.file, self.lang = file, lang
        self.source = "// 色彩\n"

    def pos(self):
        return len(self.source.encode()), self.source.count("\n") + 1

    def since(self, marker):
        return dict(file=self.file, line=marker[1], byteOffset=dict(start=marker[0], end=self.pos()[0]))

    def write(self, text):
        marker = self.pos()
        self.source += text
        return self.since(marker)


def _comparison(plan, items):
    _, _, _, required, lo, hi = plan
    n = len(items)
    count = "below" if n < lo else "above" if hi is not None and n > hi else "in-range"
    missing = sorted(i for i in required if i >= n)
    placeholders = sorted(i for i in required if i < n and items[i]["undefined"] is True)
    unknown = sorted(i for i in required if i < n and items[i]["undefined"] is None)
    status = "violated" if missing or placeholders or count != "in-range" else "unknown" if unknown else "satisfied"
    return dict(status=status, minimum=lo, maximum=hi, count=count, required=sorted(required),
                missing=missing, placeholders=placeholders, unknown=unknown)


def _project(lang, plan, formals, actuals):
    _, spec, _, _, _, _ = plan
    n = len(actuals)
    fixed = len(spec.rstrip("r"))
    assignments = {}
    for i, p in enumerate(formals):
        if spec[i] == "r":
            selected = list(range(i, n))
            binding = "collected" if selected else "empty"
        elif i >= n:
            selected = []
            binding = {"p": "missing", "o": "omitted", "d": "default"}[spec[i]]
        else:
            selected = [i]
            missing = actuals[i]["undefined"]
            if spec[i] == "d":
                binding = {True: "default", False: "bound", None: "uncertain"}[missing]
            else:
                binding = "placeholder" if missing else "bound"
        for k in selected:
            assignments[k] = i
        p.update(index=i, arguments=selected, binding=binding)
    extras = []
    for i, actual in enumerate(actuals):
        actual.update(index=i, parameter=assignments.get(i))
        if i not in assignments:
            extras.append(i)
    minimum = 0 if lang == "javascript" else spec.rfind("p") + 1
    maximum = None if lang == "javascript" or spec.endswith("r") else fixed
    issues = ["missingRequired"] if n < minimum else ["tooManyPositional"] if maximum is not None and n > maximum else []
    return dict(parameters=formals, arguments=actuals, extras=extras, issues=issues, count=n,
                shape="incompatible" if issues else "compatible", minArgs=minimum, maxArgs=maximum)


def _vector(t, terms):
    t.write("[")
    cells = []
    for i, term in enumerate(terms):
        if term == "hole":
            cells.append(dict(t.write(","), kind="hole", undefined=True))
            continue
        if isinstance(term, tuple):
            t.write("...")
            cells.extend(_vector(t, term))
        else:
            cells.append(_item(t, term, "expanded"))
        if i + 1 < len(terms):
            t.write(", ")
    t.write("]")
    return cells


def _item(t, value, kind):
    raw = {"packed": "[4, 5]", "shadow": "undefined", "constant": "side"}.get(value, str(value))
    undefined = None if value == "input" else value in ("undefined", "void 0")
    return dict(t.write(raw), kind=kind, undefined=undefined)


def _example(lang, plan):
    name, spec, groups, required, lo, hi = plan
    typed = lang != "javascript"
    file = "Layout." + _LANGS[lang]
    t = _Text(file, lang)
    t.write("function ")
    declaration = t.write("palette")
    t.write("(")
    formals = []
    for i, kind in enumerate(spec):
        if i:
            t.write(", ")
        if kind == "r":
            t.write("...")
        spot = t.write(_NAMES[i])
        if kind == "o":
            t.write("?")
        if typed:
            t.write(": number[]" if kind == "r" else ": number")
        if kind == "d":
            t.write(" = ")
            default = t.write(str(10 + i))
        else:
            default = None
        formals.append(dict(spot, kind=_KINDS[kind], default=default))
    tail = "): number" if typed else ")"
    t.write(tail + " { return 1; }\nfunction canvas(")
    if "input" in str(groups):
        t.write("input: number" if typed else "input")
    t.write(tail + " {\n")
    if "vector" in groups:
        t.write("    const offsets" + (": number[]" if typed else "") + " = ")
        vector = _vector(t, (13, 17))
        t.write(";\n")
    if "constant" in groups or "shadow" in groups:
        t.write("    const " + ("side" if "constant" in groups else "undefined")
                + (": number" if typed else "") + " = 3;\n")
    t.write("    return ")
    start = t.pos()
    t.write("palette(")
    actuals, written = [], []
    for i, group in enumerate(groups):
        if i:
            t.write(", ")
        before = t.pos()
        spread = isinstance(group, tuple) or group in ("vector", "asserted")
        if isinstance(group, tuple):
            t.write("...")
            expanded = _vector(t, group)
        elif group == "vector":
            t.write("...offsets")
            expanded = vector
        elif group == "asserted":
            t.write("...(")
            expanded = _vector(t, (23, 29))
            t.write(" as const)")
        else:
            expanded = [_item(t, group, "direct")]
        indices = list(range(len(actuals), len(actuals) + len(expanded)))
        written.append(dict(t.since(before), index=i, spread=spread, arguments=indices))
        actuals.extend(dict(x, writtenIndex=i) for x in expanded)
    t.write(")")
    site = t.since(start)
    t.write(";\n}\n")
    answer = _project(lang, plan, formals, actuals)
    answer.update(call=site, target=declaration, written=len(written), groups=written,
                  comparison=_comparison(plan, actuals))
    contract = dict(target=declaration["byteOffset"], required=[formals[i]["byteOffset"] for i in required],
                    minimum=lo, maximum=hi)
    row = dict(key=lang + "/" + name, lang=lang, file=file, source=t.source,
               selection=site["byteOffset"], contract=contract)
    return row, answer


def _guard(lang, key):
    file = "Layout." + _LANGS[lang]
    t = _Text(file, lang)
    hint = "" if lang == "javascript" else ": number"
    t.write("function ")
    name = t.write("palette")
    fixed = key in {"fixed-spread", "void", "undefined-default"}
    t.write("(" + ("" if fixed else "..."))
    t.write("shades" + hint + ("[]" if hint and not fixed else "") + (" = 3" if key == "undefined-default" else ""))
    header = ")" + hint + " { return 1; }\n"
    t.write(header)
    if key == "overload":
        t.write("function palette()" + hint + " { return 2; }\n")
    if key == "callback":
        t.write("function mesh()" + (": number[]" if hint else "") + " { return [1]; }\n")
    args = ""
    if key in {"unknown-spread", "unknown-nested", "unknown-element", "computed"}:
        args = "points" + (": number[]" if hint else "")
    elif key == "shadow-target":
        args = "palette" + (": () => number" if hint else "")
    elif key == "shadow-parameter":
        args = "undefined" + hint
    t.write("function canvas(" + args + ")" + hint + " {\n")
    if key == "mutated-vector":
        t.write("    let points = [3]; points = [4, 8];\n")
    t.write("    return ")
    payload = {
        "unknown-spread": "...points", "callback": "...mesh()", "computed": "...(points || [])",
        "shadow-target": "", "shadow-parameter": "undefined", "overload": "3", "member": "3",
        "mutated-vector": "...points", "unknown-nested": "...[1, ...points]",
        "unknown-element": "points[0]", "too-many": "...[" + ",".join(map(str, range(65))) + "]",
        "fixed-spread": "...[8]", "hole": "...[1,,3]", "void": "void 0", "undefined-default": "undefined",
    }[key]
    site = t.write(("tile." if key == "member" else "") + f"palette({payload})")
    t.write(";\n}\n")
    return dict(key=lang + "/open-" + key, file=file, source=t.source, lang=lang,
                selection=site["byteOffset"], contract=dict(target=name["byteOffset"], required=[],
                                                           minimum=0, maximum=None))


def _data():
    rows, answers = [], {}
    for lang in _LANGS:
        plans = list(_COMMON)
        if lang != "arkts":
            plans.extend(_ECMA)
        if lang != "javascript":
            plans.extend(_TYPED)
        if lang in {"typescript", "tsx"}:
            plans.append(("tuple-assertion", "pp", ("asserted",), (1,), 2, 2))
        for plan in plans:
            row, answer = _example(lang, plan)
            rows.append(row)
            answers[row["key"]] = answer
        for key in _GUARDS + (_ARK_OPEN if lang == "arkts" else ()):
            row = _guard(lang, key)
            rows.append(row)
            answers[row["key"]] = None
    if len(rows) != len(answers) or len(rows) != len({_digest([r["file"], r["source"], r["contract"]]) for r in rows}):
        raise ValueError("duplicate observations")
    return rows, answers


def inventory():
    rows, answers = _data()
    if _digest(rows) != INPUTS or _digest(answers) != LABELS:
        raise ValueError("input or label drift")
    return dict(inputs=INPUTS, labels=LABELS, rows=rows, answers=answers)


def classify(row, expected, fact, required):
    if fact.get("kind") != "argument-slots" or fact.get("comparison") is not None:
        return "invalid-kind"
    if fact.get("complete") is False:
        if (required != fact or not fact.get("reasons") or fact.get("shape") != "unknown"
                or any(fact.get(k) != [] for k in ("issues", "assumptions", "parameters", "arguments",
                                                     "extras", "groups"))
                or any(fact.get(k) is not None for k in ("call", "target", "count", "written", "minArgs", "maxArgs"))):
            return "invalid-unknown"
        return "missed" if expected else "protected"
    if not expected:
        return "overclaim"
    if (fact.get("complete") is not True or fact.get("reasons") != [] or not fact.get("assumptions")
            or any(s in json.dumps(fact) for s in ("palette", "canvas", "offsets", "column"))):
        return "invalid"
    for k, v in expected.items():
        if k != "comparison" and (k not in fact or _digest(fact[k]) != _digest(v)):
            return "wrong-" + k
    if any(item["kind"] == "hole" for item in expected["arguments"]):
        if not any("indexed" in s for s in fact["assumptions"]):
            return "unstated-hole"
    return "exact" if _digest(required) == _digest(dict(fact, comparison=expected["comparison"])) else "contract-drift"


def _query(view, row, *, required=False):
    from jstring.inspection import FACTS
    file, span, obj = row["file"], row["selection"], row["contract"]
    if FACT in FACTS:
        if required:
            return view.assess(file, **span, fact=FACT, contract=deepcopy(obj))["facts"][FACT]
        return view.at(file, **span, facts=FACT)["facts"][FACT]
    from jstring.argument_slots import SlotContract, describe
    from jstring.structure import enclosing

    def at(point):
        return view.evaluator.exact_node(file, **point)

    call = at(span)
    contract = SlotContract(file, call, at(obj["target"]), tuple(map(at, obj["required"])),
                            obj["minimum"], obj["maximum"]) if required else None
    unit = view._unit(enclosing(call), row["lang"])
    return describe(view._ensure_flow(), file, call, unit, contract=contract)


def _baseline(view, row):
    result = view.at(row["file"], **row["selection"], facts="arity,call_binding,argument_origins")
    if result["byteOffset"] != row["selection"]:
        raise ValueError("misaligned baseline")
    fields = ("complete", "reasons", "contract", "parameters", "arguments", "minArgs", "maxArgs", "issues")
    return {k: {a: v for a, v in fact.items() if a in fields} for k, fact in result["facts"].items()}


def _old(expected, facts):
    arity = facts["arity"]
    if not expected:
        return "outside-count" if arity.get("complete") else "outside"
    if not arity.get("complete"):
        return "unavailable"
    wanted = dict(contract=expected["shape"], arguments=expected["count"], parameters=len(expected["parameters"]),
                  minArgs=expected["minArgs"], maxArgs=expected["maxArgs"], issues=expected["issues"])
    return "count-only" if all(arity[k] == v for k, v in wanted.items()) else "different"


def measure(*, baseline=False, reverse=False):
    import jstring
    root = Path(jstring.__file__).parent
    engine = engine_digest(root)
    if baseline and engine != BASELINE:
        raise ValueError("baseline changed")
    data, records, times = inventory(), [], Counter()
    for row in data["rows"][::-1] if reverse else data["rows"]:
        key = row["key"]
        expected = data["answers"][key]
        entry = dict(key=key, lang=row["lang"])
        records.append(entry)
        query = _baseline if baseline else _query
        try:
            start = perf_counter_ns()
            view = jstring.Inspector({row["file"]: row["source"]})
            answer = query(view, row)
            times["new"] += perf_counter_ns() - start
            entry["answer"] = deepcopy(answer)
            if not baseline:
                start = perf_counter_ns()
                required = _query(view, row, required=True)
                times["contract"] += perf_counter_ns() - start
                entry["required"] = deepcopy(required)
            start = perf_counter_ns()
            again = query(view, row)
            times["repeat"] += perf_counter_ns() - start
            if again != entry["answer"]:
                entry["grade"] = "unstable"
            elif baseline:
                entry["grade"] = _old(expected, answer)
            else:
                entry["grade"] = classify(row, expected, answer, required)
        except Exception as exc:
            entry.update(grade="error", reason=type(exc).__name__)
    if engine_digest(root) != engine:
        raise ValueError("engine changed")
    records.sort(key=lambda r: r["key"])
    exact = [r for r in records if r["grade"] == "exact"]
    observed = {k: sum(r.get("answer", {}).get(k, {}).get("complete") is True for r in records)
                for k in ("arity", "call_binding", "argument_origins")} if baseline else {}
    return dict(engine=engine, inputs=INPUTS, labels=LABELS, reverse=reverse, baseline=baseline,
                responseSha256=_digest(records), rows=records, existing=observed,
                grades=Counter(r["grade"] for r in records),
                shape=Counter(r["answer"]["shape"] for r in exact),
                comparison=Counter(r["required"]["comparison"]["status"] for r in exact),
                languages={lang: Counter(r["grade"] for r in records if r["lang"] == lang) for lang in _LANGS},
                timesMs={k: round(v / 1e6, 3) for k, v in times.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    result = inventory() if args.mode == "freeze" else measure(baseline=args.mode == "baseline", reverse=args.reverse)
    _save(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"rows", "answers", "languages"}}, sort_keys=True))


if __name__ == "__main__":
    main()
