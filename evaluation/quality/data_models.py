"""Hand-labelled C and C++ storage projections under explicit model contracts."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


_MODELS = ("ILP32", "LP64", "LLP64")
_PANELS = ((0, 1, 2), (0, 2), (2, 1), (1, 0))


def _case(lang, group, expr, results=(None, None, None), *, layout=None):
    prefix, suffix = (layout or "/* 方格 */\r\nint cells(void) { return @; }\n").split("@")
    query = ["sheet." + lang, prefix + expr + suffix, len(prefix.encode()), len((prefix + expr).encode())]
    checks = []
    for indices in _PANELS:
        models = [_MODELS[i] for i in indices]
        values = [results[i] for i in indices]
        if None in values:
            checks.append([models, "unknown", []])
        else:
            same = len(set(values)) == 1
            checks.append([models, "same-value" if same else "different-value", [str(x) for x in values]])
    return dict(group=group, query=query, checks=checks)


def cases():
    # Each triple is independently written in ILP32 / LP64 / LLP64 order.
    # None excludes the expression for just that column. It never means zero.
    for lang in ("c", "cpp"):
        for group, expr, values in (
            ("scalar", "sizeof(char)", (1, 1, 1)),
            ("scalar", "sizeof(signed char)", (1, 1, 1)),
            ("scalar", "sizeof(unsigned short int)", (2, 2, 2)),
            ("scalar", "sizeof(int)", (4, 4, 4)),
            ("scalar", "sizeof(unsigned)", (4, 4, 4)),
            ("scalar", "sizeof(long)", (4, 8, 4)),
            ("scalar", "sizeof(signed long int)", (4, 8, 4)),
            ("scalar", "sizeof(unsigned long long)", (8, 8, 8)),
            ("scalar", "sizeof(void *)", (4, 8, 8)),
            ("result-type", "sizeof(sizeof(long))", (4, 8, 8)),
            ("result-type", "sizeof(sizeof(int)) == sizeof(void*)", (1, 1, 1)),
            ("result-type", "sizeof(sizeof(short)) - sizeof(long)", (0, 0, 4)),
            ("arithmetic", "sizeof(long) + sizeof(void *)", (8, 16, 12)),
            ("arithmetic", "sizeof(long) * sizeof(void*)", (16, 64, 32)),
            ("arithmetic", "sizeof(long) + 2 * sizeof(void*)", (12, 24, 20)),
            ("arithmetic", "sizeof(void*) - sizeof(long)", (0, 0, 4)),
            ("arithmetic", "sizeof(long) / sizeof(int)", (1, 2, 1)),
            ("arithmetic", "sizeof(long long) / sizeof(long)", (2, 1, 2)),
            ("arithmetic", "12 % sizeof(long)", (0, 4, 0)),
            ("arithmetic", "(sizeof(long) * sizeof(void*)) / (sizeof(void*) + 1)", (3, 7, 3)),
            ("arithmetic", "2147483647 - sizeof(long)", (2147483643, 2147483639, 2147483643)),
            ("cancel", "sizeof(long) - sizeof(long)", (0, 0, 0)),
            ("cancel", "sizeof(unsigned long) % 2", (0, 0, 0)),
            ("cancel", "0 * sizeof(void *) + sizeof(short)", (2, 2, 2)),
            ("cancel", "(sizeof(long) + 2) - sizeof(long)", (2, 2, 2)),
            ("predicate", "sizeof(long) == sizeof(void*)", (1, 1, 0)),
            ("predicate", "sizeof(long) != 4", (0, 1, 0)),
            ("predicate", "sizeof(void *) >= sizeof(long)", (1, 1, 1)),
            ("predicate", "sizeof(long) > 2 * sizeof(short)", (0, 1, 0)),
            ("predicate", "sizeof(long long) <= sizeof(long)", (0, 1, 0)),
            ("predicate", "sizeof(void*) < 8", (1, 0, 0)),
            ("conditional", "sizeof(long) - sizeof(void *)", (0, 0, None)),
            ("conditional", "sizeof(long) + 2147483640", (2147483644, None, 2147483644)),
            ("conditional", "24 / (sizeof(void*) - sizeof(int))", (None, 6, 6)),
            ("conditional", "24 % (8 - sizeof(long))", (0, None, 0)),
        ):
            yield _case(lang, group, expr, values)
        for expr in ("sizeof(float)", "sizeof(long double)", "sizeof(int *)", "sizeof(short[3])",
                     "sizeof(1L)", "sizeof((int)1)", "sizeof(double) == sizeof(double)",
                     "sizeof(_Bool)" if lang == "c" else "sizeof(wchar_t)"):
            yield _case(lang, "platform", expr)
        for expr in ("sizeof(long) - 10", "sizeof(short) / 0", "sizeof(char) % 0",
                     "2147483647 + 1 - sizeof(int)", "0 - 1 + sizeof(int)",
                     "sizeof(int) * 2147483647", "sizeof(int) + 2147483648"):
            yield _case(lang, "domain", expr)
        for expr in ("sizeof(int) << 1", "sizeof(long) ? 1 : 0", "sizeof(long) + 0x10",
                     "sizeof(int) * (sizeof(short) == 2)", "1 + 2", "sizeof(long) + 1U"):
            yield _case(lang, "operator", expr)
        for expr, layout in (
            ("sizeof(long)", "#define LEVEL 2\nint cells(void) { return @; }"),
            ("sizeof(grid)", "typedef long grid;\nint cells(void) { return @; }"),
            ("sizeof(struct Grid)", "struct Grid { short rows; long columns; };\nint cells(void) { return @; }"),
            ("sizeof(long)", "int cells(int count) { return @; }"),
            ("sizeof(long)", "short cells(void) { return @; }"),
            ("sizeof(long)", "int cells(void) { return @ + 2; }"),
            ("sizeof(long)", "int cells(void) { int width = 0; return @; }"),
        ):
            yield _case(lang, "context", expr, layout=layout)
        yield _case(lang, "budget", "(" * 20 + "sizeof(long)" + ")" * 20)
        yield _case(lang, "budget", " + ".join(["sizeof(int)"] * 40))


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _predict(mode, queries):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if mode == "measure":
        from jstring.data_models import DataModelContract, describe
    answers, old_values, times = [], [], Counter()
    for (file, source, start, end), panels in queries:
        begin = perf_counter_ns()
        view = Inspector({file: source})
        ev = view.evaluator
        node = ev.exact_node(file, start, end)
        if node is None:
            raise ValueError((file, start, end, ev.source_error(file)))
        unit = view._unit(enclosing(node), ev.language_of(file))
        flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
        previous = view.at(file, start, end, facts="value")["facts"]["value"]
        times["baselineNs"] += perf_counter_ns() - begin
        old_values.append(_digest(previous))
        if mode == "baseline":
            answers.append(dict(complete=previous["complete"], kind=previous.get("kind")))
            continue
        args = flow, file, node, unit
        default = describe(*args)
        if (default["complete"] or default["comparison"] != "unknown" or default["values"]
                or default["evidence"] or not default["reasons"]):
            raise ValueError("a model set is mandatory")
        readings, reasons = [], []
        for models in panels:
            contract = DataModelContract(file, node, tuple(models))
            begin = perf_counter_ns()
            fact = describe(*args, contract=contract)
            times["compareNs"] += perf_counter_ns() - begin
            if describe(*args, contract=contract) != fact:
                raise ValueError("unstable comparison")
            if fact["complete"]:
                if (fact["reasons"] or not fact["assumptions"] or not fact["evidence"]
                        or fact["byteOffset"] != dict(start=start, end=end)
                        or [v["model"] for v in fact["values"]] != models):
                    raise ValueError("invalid assumptions, location or model order")
                for site in fact["evidence"]:
                    lo, hi = site["byteOffset"]["start"], site["byteOffset"]["end"]
                    entry = ev.exact_node(file, lo, hi)
                    if not entry or entry.type != "sizeof_expression" or not start <= lo < hi <= end:
                        raise ValueError("invalid sizeof evidence")
            elif (not fact["reasons"] or fact["values"] or fact["evidence"] or fact["comparison"] != "unknown"):
                raise ValueError("partial or unexplained unknown")
            readings.append([models, fact["comparison"], [v["value"] for v in fact["values"]]])
            reasons.append(fact["reasons"])
        if old_values[-1] != _digest(view.at(file, start, end, facts="value")["facts"]["value"]):
            raise ValueError("existing value fact changed")
        answers.append(dict(checks=readings, reasons=reasons))
    return answers, _digest(old_values), times


def run(mode, rows):
    queries = [(r["query"], [c[0] for c in r["checks"]]) for r in rows]
    if len({_digest(query) for query, _ in queries}) != len(rows):
        raise ValueError("duplicate position")
    answers, old, times = _predict(mode, queries)
    scores, panels = {}, {}
    for row, answer in zip(rows, answers, strict=True):
        for key in ("total", row["group"], row["query"][0], row["checks"][0][1]):
            counts = scores.setdefault(key, Counter())
            counts["selections"] += 1
            if mode == "baseline":
                counts["valueComplete" if answer["complete"] else "valueUnknown"] += 1
            else:
                counts["correct" if row["checks"] == answer["checks"] else "wrong"] += 1
        if mode == "measure":
            for expected, actual in zip(row["checks"], answer["checks"], strict=True):
                group = panels.setdefault("/".join(expected[0]), Counter())
                group[expected[1]] += 1
                group["correct" if actual == expected else "wrong"] += 1
    return dict(schema=1, mode=mode, querySha256=_digest(queries), oracleSha256=_digest(rows),
                baselineSha256=old, predictionSha256=_digest(answers), scores=scores,
                comparisons=panels, timing=times, answers=answers)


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
