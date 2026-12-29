"""Hand-checked Python local binding paths. The snippets are inert UTF-8 input."""
from __future__ import annotations

from collections import Counter
import argparse
from hashlib import sha256
import json
from pathlib import Path
from textwrap import indent
from time import perf_counter_ns

from . import public_python_bindings as pinned


POLICY = "function-local-binding-paths-v1"
OLD = ("initialization", "binding")
NEW = "binding_paths"
FROZEN = "8832f0736356bfa4eae0c56a77fbe67bb6b926d655e35b471a35bdc4af68fb72"


def cases():
    rows = []

    def put(key, expected, body, params="flag, data", *, top=False):
        text = body if top else "def shade(" + params + "):\n" + indent(body, "    ")
        before, target, after = ("# 图形\n" + text + "\n").split("§")
        start = len(before.encode())
        rows.append(dict(key=key, group=group, source=before + target + after, expected=expected,
                         span=[start, start + len(target.encode())], line=before.count("\n") + 1))

    group = "lexical"
    put("entry", "assigned", "return §data§")
    put("future", "missing", "output = §ink§\nink = 9")
    put("after-exit", "missing", "return §band§\nband = 7")
    put("annotation", "missing", "color: int\nreturn §color§")
    put("annotated-write", "assigned", "color: int = 2\nreturn §color§")
    put("chain", "assigned", "lo = hi = data\nreturn §lo§")
    put("chain-before-store", "missing", "p = q = §p§")
    put("flatten", "assigned", "first, last = data\nreturn §last§")
    put("starred", "assigned", "first, *middle, last = data\nreturn §middle§")
    put("delete", "missing", "del data\nreturn §data§")
    put("restore", "assigned", "del data\ndata = 2\nreturn §data§")
    put("update", "missing", "§count§ += 3")
    put("nested", "assigned", "def tone():\n    return 4\nreturn §tone§")
    put("nested-later", "missing", "paint = §tone§\ndef tone():\n    return 1")
    put("class", "assigned", "class Swatch:\n    pass\nreturn §Swatch§")
    put("import-alias", "assigned", "import hue as color\nreturn §color§")
    put("select-import", "mixed", "if flag:\n    from hue import shade as sw\nreturn §sw§")
    put("normalized", "assigned", "K = 4\nreturn §K§")

    group = "arms"
    put("two-arms", "assigned", "if flag:\n    pen = 5\nelse:\n    pen = 2\nreturn §pen§")
    put("one-arm", "mixed", "if flag:\n    pen = 5\nreturn §pen§")
    put("early", "assigned", "if flag:\n    return 4\nelse:\n    step = 3\nreturn §step§")
    put("only-skip", "missing", "if flag:\n    line = 4\n    return 1\nreturn §line§")
    put("elif", "mixed", "if flag:\n    return data\nelif data:\n    span = 5\nreturn §span§")
    put("erase-one", "mixed", "if flag:\n    del data\nreturn §data§")
    put("previous-load", "assigned", "if flag:\n    top = 1\npart = top\nreturn §top§")
    put("altered-guard", "missing", "if False:\n    tone = 2\nreturn §tone§")
    put("literal-arm", "assigned", "if not 0:\n    tone = 2\nreturn §tone§")
    put("conditional-expression", "assigned", "return data if flag else §data§")
    put("earlier-item", "assigned", "return (data, §flag§)")
    put("assignment-after-read", "mixed", "if flag:\n    ink = 1\nink = §ink§ + 1")

    group = "loops"
    put("unknown-count", "mixed", "for label in data:\n    row = label\nreturn §row§")
    put("literal-empty", "missing", "for index in []:\n    part = 2\nreturn §part§")
    put("literal-one", "assigned", "for index in (4,):\n    part = index\nreturn §part§")
    put("iteration-name", "assigned", "for entry in data:\n    cell = §entry§")
    put("post-target", "mixed", "for entry in data:\n    pass\nreturn §entry§")
    put("for-else", "assigned", "for item in data:\n    continue\nelse:\n    border = 6\nreturn §border§")
    put("for-exit", "mixed", "for item in data:\n    if item:\n        break\nelse:\n    border = 6\nreturn §border§")
    put("while-else", "assigned", "while flag:\n    flag = False\nelse:\n    tick = 1\nreturn §tick§")
    put("skipped", "missing", "while False:\n    tick = 1\nreturn §tick§")
    put("unconditional-break", "assigned", "while True:\n    tick = 1\n    break\nreturn §tick§")
    put("pre-break", "mixed", "while True:\n    if flag:\n        break\n    key = 3\n    break\nreturn §key§")
    put("continues", "assigned", "while flag:\n    if data:\n        continue\n    cell = 8\n    val = §cell§")
    put("early-erase", "missing", "for index in (4, 7):\n    del data\n    break\nreturn §data§")
    put("inner-exit", "assigned", "for step in data:\n    while True:\n        break\nelse:\n    edge = 4\nreturn §edge§")
    put("head-revisited", "mixed", "while §flag§:\n    del flag")
    put("target-before-read", "missing", "for item in §item§:\n    pass")

    group = "cleanup"
    put("literal-write", "assigned", "try:\n    dot = 4\nexcept:\n    pass\nreturn §dot§")
    put("opaque-value", "mixed", "try:\n    dot = data()\nexcept:\n    pass\nreturn §dot§")
    put("opaque-recovered", "assigned", "try:\n    dot = data()\nexcept:\n    dot = 0\nreturn §dot§")
    put("handler-read", "missing", "try:\n    hue = data()\nexcept:\n    return §hue§")
    put("as-name", "assigned", "try:\n    data()\nexcept Exception as shade:\n    return §shade§")
    put("cleared", "missing", "try:\n    data()\nexcept Exception as shade:\n    pass\nreturn §shade§")
    put("prior-role", "mixed", "try:\n    data()\nexcept Exception as flag:\n    pass\nreturn §flag§")
    put("try-else", "assigned", "try:\n    data()\nexcept:\n    unit=0\nelse:\n    unit=1\nreturn §unit§")
    put("all-exits", "mixed", "try:\n    if flag:\n        return data\n    face=3\nfinally:\n    v=§face§")
    put("cleanup-store", "assigned", "try:\n    data()\nfinally:\n    face=3\nreturn §face§")
    put("cleanup-break", "assigned", "while True:\n    try:\n        break\n    finally:\n        face=2\nreturn §face§")
    put("cleanup-deletion", "missing", "try:\n    pass\nfinally:\n    del flag\nreturn §flag§")
    put("with-target", "assigned", "with data as brush:\n    return §brush§")
    put("suppression", "mixed", "with data:\n    layer=flag()\nreturn §layer§")
    put("second-context", "mixed", "with data as box, flag as brush:\n    pass\nreturn §brush§")

    group = "protect"
    put("module", "unknown", "height = 3\nwidth = §height§", top=True)
    put("class-body", "unknown", "class Label:\n    pad=2\n    size=§pad§", top=True)
    put("annotation-only", "unknown", "def f(label: §Shade§):\n    pass", top=True)
    put("free-name", "unknown", "return §color§")
    put("global", "unknown", "global hue\nhue=1\nreturn §hue§")
    put("nonlocal", "unknown", "tone=3\ndef inner():\n    nonlocal tone\n    return §tone§")
    put("closure-write", "unknown", "tone=0\ndef inner():\n    nonlocal tone\n    tone=1\ninner()\nreturn §tone§")
    put("dynamic", "unknown", "locals()\nreturn §data§")
    put("expression-store", "unknown", "if (tone:=flag):\n    return §tone§")
    put("lambda", "unknown", "return lambda: §flag§")
    put("comprehension", "unknown", "return [§n§ for n in data]")
    put("pattern", "unknown", "match data:\n    case [cell]:\n        return §cell§")
    put("target", "unknown", "§sample§=7")
    put("attribute", "unknown", "return data.§height§")
    put("dead", "unknown", "return 3\nreturn §data§")
    put("prior-failure", "unknown", "part = value\nvalue = 1\nreturn §value§")
    put("never", "unknown", "while True:\n    continue\nreturn §data§")
    put("skipped-operand", "unknown", "return False and §data§")
    put("not-entered", "unknown", "try:\n    value = 1\nexcept:\n    return §value§")
    put("generator", "unknown", "yield §data§")
    return rows


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def inventory(rows):
    if len({(r["source"], *r["span"]) for r in rows}) != len(rows) or len({r["key"] for r in rows}) != len(rows):
        raise ValueError("duplicate input or identifier")
    groups = {}
    for row in rows:
        groups.setdefault(row["group"], Counter())[row["expected"]] += 1
    return dict(sites=len(rows), groups=groups, sha256=_digest(rows))


def _query(source, row, key):
    """Adapt the fact key only. Use a private entry solely until registration."""
    from jstring import Inspector
    from jstring.inspection import FACTS

    file = pinned.FILE
    start, end = row["span"]
    view = Inspector({file: source})
    if key != NEW or key in FACTS:
        def inspect():
            return view.at(file, start, end, facts=key)
    else:
        from jstring.binding_paths import describe
        from jstring.dataflow import DataFlow
        from jstring.structure import enclosing
        from jstring.typed_calls import TypedCalls

        ev = view.evaluator
        node = ev.exact_node(file, start, end)
        unit = view._unit(enclosing(node), "python")
        flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)

        def inspect():
            selection = view.at(file, start, end, facts="syntax")
            return dict(selection, facts={NEW: describe(flow, file, node, unit)})

    first = inspect()
    repeated = inspect()
    if first != repeated:
        return dict(status="unstable", reason="answer changed")
    fact = first["facts"][key]
    if key == NEW:
        first = dict(first, facts={"binding": fact})
        key = "binding"
    status, reason = pinned.classify(first, key, row)
    return dict(status=status, reason=reason, evidence=fact, conditional=fact.get("conditional"))


def _get(source, row, key):
    try:
        return _query(source, row, key)
    except Exception as exc:
        return dict(status="error", reason=type(exc).__name__)


def score(row, result, *, candidate=True):
    status = result["status"]
    expected = row["expected"]
    if status not in {"missing", "assigned", "mixed", "unknown"}:
        return status
    if status == "unknown":
        return "protected" if expected == "unknown" else "missed"
    if candidate:
        fact = result["evidence"]
        if (fact.get("kind") != "binding-paths" or fact.get("scope") != "function"
                or type(fact.get("conditional")) is not bool or not fact.get("assumptions")
                or not any(s.get("role") == "read" and s.get("byteOffset") == fact.get("byteOffset")
                           and s.get("file") == pinned.FILE for s in fact.get("evidence", []))):
            return "invalid"
    if expected == status:
        return "matched"
    if expected == "unknown":
        return "overclaimed"
    if status == "assigned":
        return "false-assigned"
    return "different"


def _start():
    import jstring
    root = Path(jstring.__file__).parent
    return root, pinned.engine_digest(root)


def run(*, baseline=False):
    rows = cases()
    if inventory(rows)["sha256"] != FROZEN:
        raise ValueError("changed teaching inputs")
    root, digest = _start()
    if baseline and digest != pinned.ENGINE:
        raise ValueError("changed baseline engine")
    keys = OLD if baseline else (*OLD, NEW)
    grades, details, conditional, times = {}, [], {}, {}
    for key in keys:
        grades[key] = Counter()
        conditional[key] = Counter()
        begin = perf_counter_ns()
        for row in rows:
            result = _get(row["source"], row, key)
            grade = score(row, result, candidate=key == NEW)
            details.append(dict(key=row["key"], fact=key, group=row["group"], expected=row["expected"],
                                grade=grade, **result))
            grades[key][grade] += 1
            if result.get("conditional"):
                conditional[key][grade] += 1
        times[key] = round((perf_counter_ns() - begin) / 1e6, 3)
    changes = {}
    if not baseline:
        for old in OLD:
            prev = {d["key"]: d for d in details if d["fact"] == old}
            changes[old] = Counter(prev[d["key"]]["grade"] + " -> " + d["grade"]
                                   for d in details if d["fact"] == NEW)
    if pinned.engine_digest(root) != digest:
        raise ValueError("engine changed")
    return dict(policy=POLICY, engineSha256=digest, inventory=inventory(rows), grades=grades,
                conditional=conditional, changes=changes, rowsSha256=_digest(details),
                timesMs=times, rows=details)


def compare(directory, *, reverse=False):
    """Only the frozen public read selection. Reuse the untouched binding classifier."""
    snippets, manifest = pinned.load_fixture(directory)
    root, digest = _start()
    selected = [r for r in manifest["lines"] if "span" in r]
    if reverse:
        selected.reverse()
    details = []
    start = perf_counter_ns()
    for row in selected:
        result = _get(snippets[row["case"]], row, NEW)
        meta = {k: row[k] for k in ("case", "fixtureLine", "line", "span", "label", "detail", "scope")}
        details.append(dict(meta, **result))
    elapsed = (perf_counter_ns() - start) / 1e6
    details.sort(key=lambda item: item["fixtureLine"])
    if pinned.engine_digest(root) != digest:
        raise ValueError("engine changed")
    conditional = [r for r in details if r.get("conditional") and r["status"] in {"missing", "assigned", "mixed"}]
    return dict(policy=pinned.POLICY, engineSha256=digest, manifestSha256=manifest["sha256"],
                elapsedMs=round(elapsed, 3), rowsSha256=_digest(details), rows=details,
                conditional=pinned.summarize(conditional, manifest["cases"])["labels"],
                **pinned.summarize(details, manifest["cases"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("inventory", "baseline", "candidate", "compare"), default="inventory")
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode == "inventory":
        report = dict(inventory=inventory(cases()), rows=cases())
    elif args.mode == "compare":
        if not args.fixture:
            parser.error("compare requires a pinned --fixture directory")
        report = compare(args.fixture, reverse=args.reverse)
    else:
        report = run(baseline=args.mode == "baseline")
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, sort_keys=True, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k not in {"rows", "byCase"}}, sort_keys=True))
