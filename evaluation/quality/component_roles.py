"""Independent role and call witnesses across small source-only module edits."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from .architecture import _case, _check, _fingerprint, _position, fixtures
from .public_python_bindings import engine_digest


RELEASE = "1257c71eb5cb31762b43987be08a5e9435e65a8ec8f8ca8efd70d9d4669735cc"
FROZEN = "b8d89186ea6665958303645af893b57588db96d710334ac80aa9bf23a12b8330"


def _manager(sources, module, operations, status, observed, *sites):
    return _case("manager", sources, dict(manager=module, operations=operations), status, observed, sites)


def _placement(sources, modules, adapters, ordinary, status, observed, misplaced=()):
    # Resolve hand-marked witnesses to byte positions before submitting the
    # document. The expected misplaced declarations never enter the contract.
    doc = dict(modules=modules, adapters=adapters, ordinary=ordinary, expected=list(misplaced))
    case = _case("adapter-placement", sources, doc, status, observed)
    case["misplaced"] = case["contract"].pop("expected")
    return case


def _python_calls():
    desk = "from paper import sample as read\n§desk|def plan(): read()§\n"
    paper = "# 尺寸\n§raw|def sample(): pass§\n"
    paint = "§other|def sample(): pass§\n"
    chart = "import paint as strip\n§view|def preview(): strip.sample()§\n"
    open_site = "§open|def tint(pick): pick()§\n"
    base = {"desk.py": desk, "paper.py": paper, "paint.py": paint}
    use = ("desk", "raw", "read()", "allowed")
    other = ("view", "raw", "strip.sample()", "outside")
    dynamic = ("open", None, "pick()", "unresolved")

    def example(files, status, count, *sites):
        return _manager(files, "desk.py", ["$raw"], status, count, use, *sites)

    yield example({**base, "chart.py": chart}, "conforms", 0)
    # A same-length module import edit changes the target, not the call range.
    changed = "import paper as strip\n§view|def preview(): strip.sample()§\n"
    yield example({**base, "chart.py": changed}, "deviation", 1, other)
    yield example({**base, "chart.py": changed + open_site}, "deviation", 1, other, dynamic)
    yield example({**base, "chart.py": chart + open_site}, "unknown", None, dynamic)
    shadow = "from paper import sample as read\n§show|def draw(read): read()§\n"
    yield example({**base, "chart.py": shadow}, "unknown", None, ("show", None, "read()", "unresolved"))
    yield example(base, "conforms", 0)
    local = paper + "§mirror|def copy(): sample()§\n"
    yield example({**base, "paper.py": local}, "deviation", 1, ("mirror", "raw", "sample()", "outside"))
    nested = "from desk import plan\n§view|def preview(): plan()§\n"
    yield example({**base, "chart.py": nested}, "conforms", 0)
    twice = "from paper import sample as read\n§view|def draw(): read()§\n§footer|def footer(): read()§\n"
    yield example({**base, "chart.py": twice}, "deviation", 2,
                  ("view", "raw", "read()", "outside"), ("footer", "raw", "read()", "outside"))


def _java_calls():
    base = {
        "sheet/Scale.java": "package sheet;\npublic class Scale { §ink|public static void set(int n){}§ }",
        "color/Scale.java": "package color;\npublic class Scale { §hue|public static void set(int n){}§ }",
        "draw/Chart.java": "package draw;\nimport sheet.Scale;\npublic class Chart { "
                           "§desk|public static void size(){Scale.set(3);}§ }",
    }
    view = "draw/Mark.java"
    direct = "public class Mark { §a|public static void grid(){Scale.set(2);}§ }"
    selected = "package draw;\nimport sheet.Scale;\n" + direct
    other = "package draw;\nimport color.Scale;\n" + direct
    allowed = ("desk", "ink", "Scale.set(3)", "allowed")
    outside = ("a", "ink", "Scale.set(2)", "outside")

    def example(files, status, count, *sites):
        return _manager(files, "draw/Chart.java", ["$ink"], status, count, allowed, *sites)

    yield example({**base, view: other}, "conforms", 0)
    yield example({**base, view: selected}, "deviation", 1, outside)
    qualified = "package draw;\npublic class Mark { §a|public static void grid(){sheet.Scale.set(2);}§ }"
    yield example({**base, view: qualified}, "deviation", 1, ("a", "ink", "sheet.Scale.set(2)", "outside"))
    imported = ("package draw;\nimport static sheet.Scale.set;\n"
                "public class Mark { §a|public static void grid(){set(9);}§ }")
    yield example({**base, view: imported}, "deviation", 1, ("a", "ink", "set(9)", "outside"))
    mixed = ("package draw;\nimport sheet.Scale;\npublic class Mark { "
             "§a|public static void grid(){Scale.set(2);Swatch.line();}§ }")
    unresolved = ("a", None, "Swatch.line()", "unresolved")
    yield example({**base, view: mixed}, "deviation", 1, outside, unresolved)
    missing = "package draw;\npublic class Mark { §a|public static void grid(){Swatch.line();}§ }"
    yield example({**base, view: missing}, "unknown", None, unresolved)
    yield example({**base, view: missing,
                   "draw/Swatch.java": "package draw;\npublic class Swatch { public static void line(){} }"},
                  "conforms", 0)
    overloaded = ("package sheet;\n// 明度\npublic class Scale { §b|public static void set(long n){}§ "
                  "§ink|public static void set(int n){}§ }")
    two = ("package draw;\nimport sheet.Scale;\npublic class Mark { "
           "§a|public static void grid(){Scale.set(2L);Scale.set(2);}§ }")
    yield example({**base, "sheet/Scale.java": overloaded, view: two}, "deviation", 1, outside)
    yield example({**base, "sheet/Scale.java": overloaded}, "conforms", 0)


def _python_placement():
    # The document classifies two illustrative device-dependent paper and
    # color functions, regardless of which module happens to contain them.
    width = "§w|def width(): pass§\n"
    ink = "§i|def ink(): pass§\n"
    box = "§b|def box(): pass§\n"
    draw = "§d|def sheet(mark): mark()§\n"
    extra = "§a|def angle(): pass§\n"
    designated = ["press.py"]
    adapters, ordinary = ["$w", "$i"], ["$b", "$d"]
    yield _placement({"press.py": width + ink, "paper.py": box + draw},
                     designated, adapters, ordinary, "conforms", 0)
    yield _placement({"press.py": width, "paper.py": ink + box + draw},
                     designated, adapters, ordinary, "deviation", 1, ["$i"])
    yield _placement({"press.py": width + box, "paper.py": ink + draw},
                     designated, adapters, ordinary, "deviation", 2, ["$b", "$i"])
    yield _placement({"press.py": width + ink + box, "paper.py": draw},
                     designated, adapters, ordinary, "deviation", 1, ["$b"])
    yield _placement({"press.py": width + ink, "paper.py": box + draw + extra},
                     designated, adapters, ordinary, "unknown", None)
    yield _placement({"press.py": width, "paper.py": box + draw + extra, "paint.py": ink},
                     ["press.py", "paint.py"], adapters, [*ordinary, "$a"], "conforms", 0)
    yield _placement({"press.py": width, "paper.py": box + draw, "paint.py": ink},
                     ["press.py", "paint.py"], adapters, [*ordinary, "$i"], "unknown", None)
    yield _placement({"press.py": "# 色卡\n" + width + ink, "paper.py": draw + box},
                     designated, adapters, ordinary, "conforms", 0)


def _java_placement():
    paper, paint, art = "paper/Panel.java", "paint/Panel.java", "draw/Canvas.java"
    a = "§a|public static void step(){}§"
    b = "§b|public static void step(){}§"
    c = "§c|public static void step(int v){}§"
    d = "§d|public static void step(int pitch){}§"
    e = "§e|public static void ink(){}§"

    def files(top, bottom, third=""):
        result = {paper: "package paper;\npublic class Panel { " + top + " }",
                  paint: "package paint;\npublic class Panel { " + bottom + " }"}
        if third:
            result[art] = "package draw;\npublic class Canvas { " + third + " }"
        return result

    yield _placement(files(a, b, e), [paint], ["$b"], ["$a", "$e"], "conforms", 0)
    yield _placement(files(a + c, b, e), [paint], ["$b", "$c"], ["$a", "$e"], "deviation", 1, ["$c"])
    yield _placement(files(a + c, b + d, e), [paint], ["$b", "$c"], ["$a", "$d", "$e"],
                     "deviation", 2, ["$c", "$d"])
    yield _placement(files(a, b + d, e), [paint], ["$b"], ["$a", "$d", "$e"],
                     "deviation", 1, ["$d"])
    yield _placement(files(a, b + c, e), [paint], ["$b", "$c"], ["$a", "$e"], "conforms", 0)
    yield _placement(files(a, b + c), [paint, art], ["$b", "$c"], ["$a"], "unknown", None)
    yield _placement(files(a, b), [paint], ["$b", "$b"], ["$a"], "unknown", None)
    yield _placement(files(a, b, "/* 色彩 */" + e), [paint, art], ["$b", "$e"], ["$a"],
                     "conforms", 0)


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _cases():
    streams = {"python-manager": _python_calls, "java-manager": _java_calls,
               "python-adapter": _python_placement, "java-adapter": _java_placement}
    seen = {_fingerprint(old["sources"]) for old in fixtures()}
    rows = []
    for name, stream in streams.items():
        for step, case in enumerate(stream(), 1):
            key = _fingerprint(case["sources"])
            if key in seen:
                raise ValueError("duplicate snapshot, including earlier architecture examples")
            seen.add(key)
            if case["status"] != "unknown":
                count = (len(case["misplaced"]) if "misplaced" in case else
                         sum(edge[-1] == "outside" for edge in case["sites"]))
                if case["observed"] != count or bool(count) != (case["status"] == "deviation"):
                    raise ValueError("inconsistent hand-witness count")
            rows.append(dict(stream=name, step=step, **case))
    return rows


def inventory():
    rows = _cases()
    if _digest(rows) != FROZEN:
        raise ValueError("changed role examples or witnesses")
    return dict(protocol=1, digest=FROZEN, rows=rows)


def _rejected(answer):
    return (answer.get("kind") == "architecture" and answer.get("check") is None
            and answer.get("status") == "unknown" and answer.get("complete") is False
            and bool(answer.get("reasons")) and answer.get("observed") is None
            and all(answer.get(k) == [] for k in ("modules", "definitions", "sites")))


def _grade(row, answer, repeat):
    issue = _check(row, answer, repeat)
    if issue:
        return issue
    if row["status"] == "unknown" and not row["sites"]:
        return None if _rejected(answer) else "invalid-document"
    if row["group"] == "adapter-placement":
        expected = [_position(row["sources"], ref) for ref in row["misplaced"]]
        actual = []
        for d in answer["definitions"]:
            if type(d.get("outside")) is not bool:
                return "outside-flag"
            if d["outside"]:
                actual.append({k: d[k] for k in ("file", "line", "byteOffset")})
        if sorted(expected, key=_digest) != sorted(actual, key=_digest):
            return "misplaced"
    return None


def _probe(row, previous):
    from jstring import Inspector
    from jstring.architecture import Architecture

    sources, doc = row["sources"], row["contract"]
    issues, evidence = [], {}
    start = perf_counter_ns()
    # Reversing insertion order exercises deterministic source identities.
    fresh = Inspector(dict(reversed(sources.items())))
    scope = Architecture(fresh)
    answer = scope.describe(doc)
    cold = perf_counter_ns() - start
    start = perf_counter_ns()
    again = scope.describe(doc)
    warm = perf_counter_ns() - start
    issue = _grade(row, answer, again)
    if issue:
        issues.append(issue)
    if scope.snapshot != doc["snapshot"]:
        issues.append("snapshot")
    evidence["answer"] = answer
    if answer != again:
        evidence["repeat"] = again

    update = 0
    if previous is None:
        view, active, current = fresh, scope, answer
    else:
        before, old, old_doc, old_answer = previous
        start = perf_counter_ns()
        view = before.updated(sources)
        active = Architecture(view)
        current = active.describe(doc)
        update = perf_counter_ns() - start
        evidence["updated"] = current
        if active.snapshot != doc["snapshot"] or _digest(current) != _digest(answer):
            issues.append("cold-difference")
        if active.describe(doc) != current:
            issues.append("updated-unstable")
        evidence["stale"] = active.describe(old_doc)
        evidence["future"] = old.describe(doc)
        if not all(_rejected(evidence[k]) for k in ("stale", "future")):
            issues.append("cross-snapshot")
        if old.describe(old_doc) != old_answer:
            issues.append("previous-changed")
    return (view, active, doc, deepcopy(current)), dict(issues=issues, **evidence), (cold, warm, update)


def run(data, engine_sha256=RELEASE, reverse=False):
    import jstring

    directory = Path(jstring.__file__).parent
    if engine_digest(directory) != engine_sha256:
        raise ValueError("wrong architecture engine")
    cold = repeat = update = transitions = 0
    states, answers = {}, {}
    matched, failures = Counter(), []
    rows = data["rows"]
    for row in (reversed(rows) if reverse else rows):
        name, step = row["stream"], row["step"]
        key = name + "-" + str(step)
        previous = states.get(name)
        try:
            state, result, times = _probe(row, previous)
            states[name] = state
            cold += times[0]
            repeat += times[1]
            update += times[2]
            transitions += int(previous is not None)
        except Exception as exc:
            states.pop(name, None)
            result = dict(issues=["exception"], exception=type(exc).__name__)
        answers[key] = result
        if result["issues"]:
            failures.append(dict(key=key, issues=result["issues"]))
        else:
            matched[row["status"]] += 1
    if engine_digest(directory) != engine_sha256:
        raise ValueError("engine changed during replay")
    return dict(inventory=data["digest"], engine=engine_sha256, cases=len(rows), transitions=transitions,
                matched=matched, failures=failures, reverse=reverse, coldNs=cold, repeatNs=repeat,
                updatedNs=update, digest=_digest({k: v.get("answer") for k, v in answers.items()}),
                evidenceDigest=_digest(answers), evidence=answers)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("freeze", "run"))
    cli.add_argument("--engine-sha256", default=RELEASE)
    cli.add_argument("--reverse", action="store_true")
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    data = inventory()
    report = data if args.mode == "freeze" else run(data, args.engine_sha256, args.reverse)
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2, sort_keys=True)
    print(json.dumps({k: v for k, v in report.items() if k not in {"rows", "evidence"}}, sort_keys=True))


if __name__ == "__main__":
    main()
