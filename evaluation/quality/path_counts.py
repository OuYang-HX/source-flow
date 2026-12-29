"""Closed statement-path labels. Neither import nor execute any fixture."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


def _render(items, python):
    """Render the same written decisions across different grammars."""
    if python and not items:
        return "pass"
    parts = []
    for item in items:
        if item == "return":
            parts.append("return" if python else "return;")
            continue
        guard, yes, no = item
        if python:
            indent = lambda text: "\n    " + text.replace("\n", "\n    ")
            branch = f"if {guard}:" + indent(_render(yes, True))
            if no is not None:
                branch += "\nelse:" + indent(_render(no, True))
        else:
            guard = guard.replace("True", "true").replace(" and ", " && ")
            branch = f"if ({guard}) {{ " + _render(yes, False) + " }"
            if no is not None:
                branch += " else { " + _render(no, False) + " }"
        parts.append(branch)
    return "\n".join(parts)


def _case(ext, group, body, expected=None, *, method=False):
    if ext == "py":
        prefix, suffix = "# 布局\r\n", "\n"
        target = "def layout(wide, tall):\n    " + body.replace("\n", "\n    ")
    elif ext == "java":
        prefix, suffix = "// 布局\r\nclass Sheet { ", " }\n"
        target = "void layout(boolean wide, boolean tall) { " + body + " }"
    else:
        prefix, suffix = "// 布局\r\n", "\n"
        params = "wide, tall" if ext == "js" else "wide: boolean, tall: boolean"
        if method:
            prefix, suffix = prefix + "class Sheet { ", " }\n"
        target = ("" if method else "function ") + f"layout({params}) {{ " + body + " }"
    query = ["sheet." + ext, prefix + target + suffix, len(prefix.encode()), len((prefix + target).encode())]
    labels = None
    limits = [["0", "unknown"], ["9" * 78, "unknown"]]
    if expected is not None:
        returns, falls = expected
        count = returns + falls
        labels = dict(count=str(count), returns=str(returns), fallthrough=str(falls))
        limits = [[str(count - 1), "over-limit"], [str(count), "within-limit"],
                  [str(count + 1), "within-limit"]]
    return dict(group=group, query=query, labels=labels, limits=limits)


def cases():
    # Hand-labelled (return, fall-through) leaves. Decisions are written
    # occurrences, even if their predicates are equal or constant.
    done = ("return",)
    split = (("wide", (), None),)
    guard = (("tall", done, None),)
    for ext in ("java", "py", "js", "ts", "tsx"):
        py = ext == "py"
        for group, items, expected in (
            ("straight", (), (0, 1)),
            ("straight", done, (1, 0)),
            ("decision", split, (0, 2)),
            ("decision", (("wide", (), ()),), (0, 2)),
            ("decision", (("True", (), done),), (1, 1)),
            ("decision", (("wide and tall", done, done),), (2, 0)),
            ("sequence", split * 3, (0, 8)),
            ("sequence", split + guard, (2, 2)),
            ("sequence", guard + split, (1, 2)),
            ("sequence", guard * 3 + done, (4, 0)),
            ("join", (("wide", split, None),), (0, 3)),
            ("join", (("wide", split, split),), (0, 4)),
            ("join", (("wide", guard, None),) + guard, (3, 2)),
            ("join", (("wide", split, guard),) + done, (4, 0)),
            ("join", (("wide", guard, split),) + split * 2, (1, 12)),
            ("join", (("wide", guard + done, split + done),), (4, 0)),
        ):
            yield _case(ext, group, _render(items, py), expected)
        # Closed products, no traversal of the exponentially many paths.
        for depth in (16, 64, 120):
            yield _case(ext, "large", _render(split * depth, py), (0, 2 ** depth))
        yield _case(ext, "large", _render(split * 82 + guard + split * 12, py), (2 ** 82, 2 ** 94))
        chain = ("if wide:\n    return\nelif tall:\n    pass\nelse:\n    return" if py
                 else "if (wide) { return; } else if (tall) {} else { return; }")
        yield _case(ext, "chain", chain, (2, 1))
        if ext != "java":
            yield _case(ext, "disconnected", _render(done + split * 3, py), (1, 0))
        if ext in {"js", "ts", "tsx"}:
            yield _case(ext, "method", _render(split + guard + done, py), (4, 0), method=True)
        deep = done
        for _ in range(36):
            deep = (("wide", deep, None),)
        yield _case(ext, "budget", _render(deep, py))
        yield _case(ext, "budget", _render(split * 255, py))
        for group, body in (
            ("loop", "while wide: pass" if py else "while (wide) {}"),
            ("loop", "while wide: return" if py else "while (wide) { return; }"),
            ("jump", "while wide: break" if py else "while (wide) { break; }"),
            ("jump", "while wide: continue" if py else "while (wide) { continue; }"),
            ("exception", "if tall: raise ValueError" if py else "if (tall) { throw null; }"),
            ("exception", "try:\n    return\nfinally:\n    pass" if py else "try { return; } finally {}"),
            ("choice", "level = 1 if wide else 2" if py else
             ("int" if ext == "java" else "let") + " level = wide ? 1 : 2;"),
            ("nested", "def other():\n    return" if py else
             ("class Other { void paint() {} }" if ext == "java" else "function other() { return; }")),
        ):
            yield _case(ext, group, body)
        if py:
            yield _case(ext, "jump", "yield 1")
            yield _case(ext, "exception", "assert wide")
        else:
            yield _case(ext, "jump", "panel: { if (wide) break panel; }")
            yield _case(ext, "choice", "switch (1) { case 1: return; default: return; }")


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _measure(mode, queries):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.typed_calls import TypedCalls
    if mode == "measure":
        from jstring.path_counts import PathContract, describe
    answers, graphs, elapsed = [], [], Counter()
    for (file, source, start, end), limits in queries:
        begin = perf_counter_ns()
        view = Inspector({file: source})
        ev = view.evaluator
        node = ev.exact_node(file, start, end)
        if node is None or node.type not in {
            "function_definition", "method_declaration", "function_declaration", "method_definition"
        }:
            raise ValueError((file, start, end, ev.source_error(file)))
        unit = view._unit(node, ev.language_of(file))
        flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
        graph = unit.cfg.describe(node)
        elapsed["graphNs"] += perf_counter_ns() - begin
        graphs.append(_digest(graph))
        if mode == "baseline":
            answers.append(dict(complete=graph["complete"], complexity=graph["complexity"]))
            continue
        args = flow, file, node, unit
        begin = perf_counter_ns()
        answer = describe(*args)
        elapsed["countNs"] += perf_counter_ns() - begin
        if answer != describe(*args) or "comparison" in answer:
            raise ValueError("unstable count or unexpected default limit")
        values = None
        if answer["complete"]:
            if answer["reasons"] or answer["byteOffset"] != dict(start=start, end=end):
                raise ValueError("incorrect evidence")
            values = {key: answer[key] for key in ("count", "returns", "fallthrough")}
        elif not answer["reasons"] or any(key in answer for key in ("count", "returns", "fallthrough")):
            raise ValueError("unexplained or partial result")
        checks = []
        begin = perf_counter_ns()
        for limit in limits:
            checked = describe(*args, contract=PathContract(file, node, limit))
            checks.append(checked.pop("comparison"))
            if checked != answer:
                raise ValueError("comparison changed measurement")
        elapsed["contractNs"] += perf_counter_ns() - begin
        if _digest(unit.cfg.describe(node)) != graphs[-1]:
            raise ValueError("shared graph changed")
        answers.append(dict(values=values, checks=checks, reasons=answer["reasons"]))
    return answers, _digest(graphs), elapsed


def run(mode, rows):
    queries = [(r["query"], [maximum for maximum, _ in r["limits"]]) for r in rows]
    if len({_digest(q[0]) for q in queries}) != len(rows):
        raise ValueError("duplicate query")
    answers, graphs, elapsed = _measure(mode, queries)
    scores, contracts = {}, Counter()
    for row, answer in zip(rows, answers, strict=True):
        labels = row["labels"]
        for key in ("total", row["group"], "unknown" if labels is None else "known"):
            counts = scores.setdefault(key, Counter())
            counts["sites"] += 1
            if mode == "baseline":
                counts["graphComplete" if answer["complete"] else "graphUnknown"] += 1
                if labels and answer["complete"] and str(answer["complexity"]) != labels["count"]:
                    counts["differentMetric"] += 1
            elif answer["values"] == labels:
                counts["correct"] += 1
            else:
                counts["wrong"] += 1
        if mode == "measure":
            for (_, expected), check in zip(row["limits"], answer["checks"], strict=True):
                contracts[expected] += 1
                contracts["correct" if expected == check else "wrong"] += 1
    return dict(schema=1, mode=mode, querySha256=_digest(queries), oracleSha256=_digest(rows),
                graphSha256=graphs, predictionSha256=_digest(answers), scores=scores,
                contracts=contracts, timing=elapsed, answers=answers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("freeze", "baseline", "measure"), required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    frozen = list(cases())
    if args.mode == "freeze":
        with args.cases.open("x", encoding="utf-8") as stream:
            json.dump(frozen, stream, sort_keys=True)
        print(_digest(frozen))
        return
    if not args.out:
        parser.error("measurement requires --out")
    rows = json.loads(args.cases.read_text(encoding="utf-8"))
    if _digest(rows) != _digest(frozen):
        raise ValueError("frozen input changed")
    report = run(args.mode, rows)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k != "answers"}, sort_keys=True))


if __name__ == "__main__":
    main()
