"""Pre-labelled loop counts and explicit budget contracts. Never execute the input."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


def _case(group, lang, head, loop, count, *, tail="", params="wide", module=""):
    if lang == "py":
        prefix = module + f"def layout({params}):\n    " + head.replace("\n", "\n    ")
        loop = loop.replace("\n", "\n    ")
        suffix = tail.replace("\n", "\n    ") + "\n"
    else:
        prefix = "class Canvas { void layout(boolean wide) { " + head
        suffix = tail + " } }"
    start = len(prefix.encode())
    query = ["layout." + lang, prefix + loop + suffix, start, start + len(loop.encode())]
    if type(count) is int:
        expected = dict(status="finite", bounded=True, count=str(count))
        budgets = [(str(count), "within"), (str(count + 1), "within")]
        if count:
            budgets.append((str(count - 1), "exceeded"))
    else:
        expected = dict(status=count, bounded=False if count == "persistent" else None)
        label = "exceeded" if count == "persistent" else "unknown"
        budgets = [("0", label), ("9" * 78, label)]
    return dict(group=group, query=query, expected=expected, budgets=budgets)


def cases():
    # Manually counted progressions, including reversed comparisons and empty
    # cycles. No iteration through the advertised iteration space is needed.
    for start, guard, update, count in (
        (1, "n < 8", "n += 3", 3), (1, "n < 7", "n += 3", 2),
        (1, "n <= 7", "n += 3", 3), (1, "7 >= n", "n = 3 + n", 3),
        (7, "n > 1", "n -= 3", 2), (7, "n >= 1", "n -= 3", 3),
        (5, "-2 < n", "n = n - 2", 4), (-2, "n < 2", "n += 3", 2),
        (0, "n <= 0", "n += 1", 1), (0, "n >= 0", "n -= 2", 1),
        (2, "n < 1", "n -= 1", 0), (-1, "n >= 1", "n += 0", 0),
        (2, "n != 2", "n -= 1", 0), (3, "n == 3", "n -= 1", 1),
        (4, "n == 3", "n += 1", 0), (1, "n != 10", "n += 3", 3),
        (7, "-5 != n", "n -= 4", 3), (3, "n == 3", "n += 0", "persistent"),
        (2, "n < 3", "n -= 0", "persistent"),
    ):
        yield _case("counter", "py", f"n = {start}\n", f"while {guard}: {update}", count)
        yield _case("counter", "java", f"int n = {start}; ", f"while ({guard}) {{ {update}; }}", count)
    for lang, head, loop, count in (
        ("py", "", "while False: pass", 0), ("py", "", "while True: pass", "persistent"),
        ("java", "", "for (;;) {}", "persistent"), ("java", "", "while (true) {}", "persistent"),
        ("java", "", "for (int n = 0; n < 5; ++n) {}", 5),
        ("java", "", "for (int n = 7; n >= 1; n -= 2) {}", 4),
        ("java", "int n = 3; ", "for (; n > 0; --n) {}", 3),
        ("java", "int n = 1; ", "while (n < 1);", 0),
        ("py", "n = 2\n", "while n < 4: pass", "persistent"),
        ("py", "n = 2\n", "while n != 5: n += 2", "persistent"),
        ("py", "n = 6\n", "while n != -2: n += 2", "persistent"),
        ("py", "n = 2\n", "while n <= 4: n -= 1", "persistent"),
        ("py", "n = 6\n", "while n >= 2: n += 4", "persistent"),
    ):
        yield _case("forms", lang, head, loop, count)
    for lang, head, loop, count in (
        ("java", "int n = -2147483647; ", "while (n < 2147483647) n++;", 4294967294),
        ("java", "int n = 2147483647; ", "while (n > -2147483647) --n;", 4294967294),
        ("java", "int n = 2147483645; ", "while (n < 2147483646) n += 2;", 1),
        ("java", "int n = -2147483647; ", "while (n >= -2147483647) n--;", 1),
        ("py", "n = -9007199254740991\n", "while n <= 9007199254740991: n += 1", 18014398509481983),
        ("py", "n = 9007199254740991\n", "while n > -9007199254740991: n -= 2", 9007199254740991),
    ):
        yield _case("large", lang, head, loop, count)
    for args, count in (
        ("0", 0), ("-4", 0), ("5", 5), ("4, 4", 0), ("6, 2", 0), ("-2, 3", 5),
        ("1, 8, 3", 3), ("1, 7, 3", 2), ("8, 1, -3", 3), ("7, 1, -3", 2),
        ("8, 1, 3", 0), ("1, 8, -3", 0), ("8, 8, -3", 0),
        ("-8, 2, +3", 4), ("2, -8, -3", 4), ("-4, -7, -1", 3),
        ("10, 3, -100", 1), ("1, 2, 100", 1),
        ("1" + "0" * 75, 10 ** 75),
        ("-" + "9" * 76 + ", " + "9" * 76, 2 * (10 ** 76 - 1)),
    ):
        yield _case("range", "py", "", f"for cell in range({args}): pass", count)
    for args, count in (("6", 6), ("8, 0", 0), ("12, 1, -2", 6), ("-3, 4, 2", 4)):
        yield _case("sum", "py", "total = 0\n", f"for cell in range({args}): total += cell", count,
                    tail="\nreturn total")
    for head, loop in (
        ("int n = 2147483645; ", "while (n < 2147483646) n += 3;"),
        ("int n = -2147483647; ", "while (n >= -2147483647) n -= 2;"),
        ("int n = 2147483647; ", "while (n == 2147483647) n++;"),
        ("int n = 7; ", "while (n != 2) n -= 2;"),
        ("int n = 7; ", "while (n > 2) n++;"),
        ("int n = 1; ", "while (n < 10) n = 3 - n;"),
        ("int n = 1; ", "while (n < 10) n *= 2;"),
        ("int n = 1; ", "while (n < 10) { if (wide) break; n++; }"),
        ("long n = 1; ", "while (n < 10) n++;"),
        ("int n = 1; ", "while (n < 10) { n++; n--; }"),
        ("int n = 1; ", "while (n++ < 10) {}"),
    ):
        yield _case("control", "java", head, loop, "unknown")
    for head, loop in (
        ("n = 0\n", "while n < 9007199254740992: n += 1"),
        ("n = 0\n", "while n < wide: n += 1"),
        ("n = 0\n", "while n < 10: n += wide"),
        ("n = 0\n", "while n < 10: n = 4 - n"),
        ("n = 0\n", "while n < 10: n *= 2"),
        ("if wide: n = 0\nelse: n = 1\n", "while n < 10: n += 1"),
        ("return\nn = 0\n", "while n < 10: n += 1"),
        ("", "while True: break"), ("", "while True: return"), ("", "while True: continue"),
        ("", "while False: pass\nelse: pass"),
        ("", "for row in range(0, 8, 0): pass"), ("", "for row in range(wide): pass"),
        ("", "for row in range(4.0): pass"), ("", "for row in range(True): pass"),
        ("", "for row in range(2 + 3): pass"), ("", "for row in range(*wide): pass"),
        ("", "for range in range(3): pass"), ("", "for row in range(3): break"),
        ("", "for row in range(3): continue"), ("", "for row in range(3): row += 1"),
        ("", "for row in range(3):\n    if wide: return"),
        ("", "for row in range(3): pass\nelse: pass"),
        ("", "for row in range(" + "1" * 77 + "): pass"),
        ("", "for row in values: pass"), ("", "for row in provider.range(3): pass"),
        ("total = wide\n", "for row in range(3): total += row"),
        ("range = wide\n", "for row in range(3): pass"),
    ):
        yield _case("control", "py", head, loop, "unknown")
    for options in (dict(params="range"), dict(module="range = None\n"), dict(tail="\nrange = wide"),
                    dict(module="def range(k): return ()\n"), dict(module="@wrapper\n")):
        yield _case("control", "py", "", "for row in range(3): pass", "unknown", **options)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _measure(mode, queries):
    from jstring import Inspector, loops
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if mode == "iterations":
        from jstring import iterations
    describe = loops.describe if mode == "baseline" else iterations.describe
    answers, cold, warm, contracts = [], 0, 0, 0
    for (file, source, start, end), limits in queries:
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        ev = view.evaluator
        node = ev.exact_node(file, start, end)
        if not node or node.type not in {"for_statement", "while_statement"} or ev.source_error(file):
            raise ValueError("invalid loop or selection")
        unit = view._unit(enclosing(node), ev.language_of(file))
        flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
        args = flow, file, node, unit
        answer = describe(*args)
        t1 = perf_counter_ns()
        repeat = describe(*args)
        t2 = perf_counter_ns()
        cold += t1 - t0
        warm += t2 - t1
        if answer != repeat:
            raise ValueError("unstable answer")
        if mode == "iterations":
            if answer["complete"]:
                sites = {s["role"]: s for s in answer["evidence"]}
                if answer["reasons"] or not answer["proof"] or sites["loop"]["byteOffset"] != dict(start=start, end=end):
                    raise ValueError("incorrect iteration evidence")
            elif not answer["reasons"] or answer["evidence"] or answer["status"] != "unknown":
                raise ValueError("unexplained result")
            verdicts = []
            begin = perf_counter_ns()
            for limit in limits:
                checked = iterations.check_budget(*args, maximum=limit)
                verdicts.append(checked.pop("verdict"))
                if checked != answer:
                    raise ValueError("budget changed the underlying count")
            contracts += perf_counter_ns() - begin
            answer = dict(fact={k: answer[k] for k in ("status", "bounded", "count") if k in answer},
                          verdicts=verdicts)
        answers.append(answer)
    return answers, cold, warm, contracts


def run(mode, rows):
    queries = [(r["query"], [limit for limit, _ in r["budgets"]]) for r in rows]
    if len({_digest(q) for q, _ in queries}) != len(queries):
        raise ValueError("duplicate query")
    answers, cold, warm, contracts = _measure(mode, queries)
    scores, budgets = {}, Counter()
    for row, answer in zip(rows, answers, strict=True):
        expected = row["expected"]
        for group in (row["group"], expected["status"], "total"):
            count = scores.setdefault(group, Counter())
            count["queries"] += 1
            if mode == "baseline":
                count[answer["status"]] += 1
            else:
                count["correctFact" if _digest(answer["fact"]) == _digest(expected) else "wrongFact"] += 1
        if mode == "iterations":
            for (_, label), actual in zip(row["budgets"], answer["verdicts"], strict=True):
                budgets[label] += 1
                budgets["correct" if actual == label else "wrong"] += 1
    return dict(schema=1, mode=mode, inputSha256=_digest(queries), oracleSha256=_digest(rows),
                predictionSha256=_digest(answers), scores=scores, budgets=budgets, answers=answers,
                coldNs=cold, warmNs=warm, budgetNs=contracts)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=("freeze", "baseline", "iterations"), required=True)
    cli.add_argument("--cases", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    frozen = list(cases())
    if args.mode == "freeze":
        with args.cases.open("x", encoding="utf-8") as stream:
            json.dump(frozen, stream, sort_keys=True)
        print(_digest(frozen))
        return
    if args.out is None:
        cli.error("measurement requires --out")
    rows = json.loads(args.cases.read_text(encoding="utf-8"))
    if _digest(rows) != _digest(frozen):
        raise ValueError("frozen input changed")
    report = run(args.mode, rows)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
    print(json.dumps(report["scores"], sort_keys=True))


if __name__ == "__main__":
    main()
