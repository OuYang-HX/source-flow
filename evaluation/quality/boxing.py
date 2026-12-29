"""Java conversion-site oracle. Hand-marked expression spans are removed before parsing."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


def _case(group, method, *, prefix="class Sheet { ", suffix=" }", unknown=False):
    start = "// 画布\r\n" + prefix
    raw = bytearray(start.encode())
    sites, stack = [], []
    for ch in method:
        if ch in "«‹":
            stack.append((ch, len(raw)))
        elif ch in "›»":
            mark, left = stack.pop()
            if (mark, ch) not in {("«", "»"), ("‹", "›")}:
                raise ValueError("unbalanced annotation")
            sites.append(dict(role="boxing" if mark == "«" else "unboxing",
                              byteOffset=dict(start=left, end=len(raw))))
        else:
            raw.extend(ch.encode())
    if stack or (unknown and sites):
        raise ValueError("inconsistent annotations")
    sites.sort(key=lambda site: tuple(site["byteOffset"].values()))
    query = ["Sheet.java", raw.decode() + suffix + "\n", len(start.encode()), len(raw)]
    if unknown:
        limits = [[0, "unknown"], [64, "unknown"]]
    else:
        n = len(sites)
        limits = [[n, "within-limit"], [n + 1, "within-limit"]]
        if n:
            limits.append([n - 1, "over-limit"])
    return dict(group=group, query=query, labels=None if unknown else sites, limits=limits)


def cases():
    # « » marks a boxed expression, ‹ › an unboxed one. The tags are
    # supplied independently of the syntax tree, including nested spans.
    for primitive, wrapper in (
        ("boolean", "Boolean"), ("byte", "Byte"), ("char", "Character"), ("short", "Short"),
        ("int", "Integer"), ("long", "Long"), ("float", "Float"), ("double", "Double"),
    ):
        for group, result, arg, value in (
            ("return", wrapper, primitive, "«n»"),
            ("return", primitive, "java.lang." + wrapper, "‹n›"),
            ("identity", primitive, primitive, "n"),
            ("identity", wrapper, wrapper, "n"),
            ("object", "Object", primitive, "«n»"),
            ("object", "Object", wrapper, "n"),
        ):
            yield _case(group, f"static {result} paint({arg} n) {{ return {value}; }}")
        yield _case("copy", f"static {wrapper} paint({primitive} n, {wrapper} old) {{ "
                    f"{wrapper} ink = «n»; {primitive} value = ‹old›; ink = «value»; return ink; }}")
        yield _case("equality", f"boolean same({wrapper} a, {wrapper} b) {{ return a == b; }}")
        yield _case("equality", f"boolean same({wrapper} a, {primitive} b) {{ return ‹a› != b; }}")
    for method in (
        "Integer paint() { return «12»; }",
        "Long paint() { return «12L»; }",
        "Boolean paint() { return «false»; }",
        "java.lang.Integer paint(int n) { return «(n)»; }",
        "int paint(Integer n) { return ‹(n)›; }",
        "Integer paint() { return null; }",
        "Integer paint(Integer n) { Integer a = null; a = n; return a; }",
        "boolean same(Integer a) { return null == a; }",
        "boolean same(Integer a, Object b) { return a == b; }",
        "void paint(int n) { Integer x = «n»; n = ‹x›; }",
        "void paint() { boolean a = false; return; }",
    ):
        yield _case("assignment", method)
    for method in (
        "double paint(Integer n) { return ‹n›; }",
        "double paint(int n) { return n; }",
        "long paint(Character n) { return ‹n›; }",
        "int paint(Short n) { return ‹n›; }",
        "short paint(Byte n) { return ‹n›; }",
        "float paint(Long n) { return ‹n›; }",
        "double paint(Float n) { return ‹n›; }",
        "double paint(Double n) { double y = ‹n›; return y; }",
    ):
        yield _case("widening", method)
    for method in (
        "Integer paint(Integer a, Integer b) { return «‹a› + ‹b›»; }",
        "Integer paint(Byte a, Short b) { return «‹a› - ‹b›»; }",
        "Long paint(Long a, int b) { return «‹a› * b»; }",
        "Float paint(Long a, Float b) { return «‹a› + ‹b›»; }",
        "Double paint(Float a, Double b) { return «‹a› + ‹b›»; }",
        "Double paint(Double a, int b) { return «(‹a› * b) - ‹a›»; }",
        "Integer paint(Integer a) { Integer b = «‹a› + 1»; return «‹b› + ‹a›»; }",
        "boolean same(Integer a, Integer b) { return ‹a› < ‹b›; }",
        "boolean same(Boolean a, Boolean b) { return ‹a› && ‹b›; }",
        "Boolean same(Boolean a, Boolean b) { return «a == b»; }",
        "boolean same(Boolean a) { return true || ‹a›; }",
        "boolean same(Integer a) { return a != null && ‹a› > 2; }",
        "boolean same(int a, int b) { return a + b >= b; }",
    ):
        yield _case("operators", method)
    for method in (
        "Byte paint() { return 1; }",
        "int paint(Integer n) { return (int)n; }",
        "Integer paint(int n) { return Integer.valueOf(n); }",
        "int paint(Integer n) { return n.intValue(); }",
        "Integer paint(Integer n) { return n++; }",
        "Integer paint(Integer n) { n += 1; return n; }",
        "Integer paint(int n) { var value = n; return value; }",
        "int paint(Integer[] n) { return n[0]; }",
        "int paint(Integer n, boolean b) { if (b) return n; return 0; }",
        "int paint(Integer n, boolean b) { return b ? n : 0; }",
        "int paint(Integer n) { Integer k = 1; return n.intValue(); }",
        "int paint(Integer n) { int a = n, b = n; return a; }",
        "Integer paint() { Integer n; n = 1; return n; }",
        "String paint(Integer a) { return a + \"\"; }",
        "<Integer> Integer paint(Integer n) { return n; }",
    ):
        yield _case("unsupported", method, unknown=True)
    for prefix in ("class Integer { ", "class Sheet<Integer> { ", "import palette.Integer; class Sheet { ",
                   "class Sheet { class Integer {} ", "class Sheet { int size; "):
        yield _case("scope", "Integer paint(Integer n) { return n; }", prefix=prefix, unknown=True)
    for size in (64, 65):
        value = "«1»" if size == 64 else "1"
        body = " ".join(f"Integer x{i} = {value};" for i in range(size))
        yield _case("budget", "void paint() { " + body + " }", unknown=size > 64)


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _predict(mode, queries):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.typed_calls import TypedCalls
    if mode == "measure":
        from jstring.boxing import BoxingContract, describe
    answers, symbols, elapsed = [], [], Counter()
    for (file, source, start, end), limits in queries:
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        ev = view.evaluator
        node = ev.exact_node(file, start, end)
        if node is None or node.type != "method_declaration":
            raise ValueError((start, end, ev.source_error(file)))
        unit = view._unit(node, "java")
        flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
        previous = unit.bindings.describe(node)
        elapsed["bindingsNs"] += perf_counter_ns() - t0
        symbols.append(_digest(previous))
        if mode == "baseline":
            answers.append(dict(complete=previous["complete"]))
            continue
        args = flow, file, node, unit
        t0 = perf_counter_ns()
        fact = describe(*args)
        elapsed["countNs"] += perf_counter_ns() - t0
        if "comparison" in fact or describe(*args) != fact:
            raise ValueError("unrequested contract or unstable measurement")
        sites = None
        if fact["complete"]:
            if fact["reasons"] or not fact["assumptions"] or fact["byteOffset"] != dict(start=start, end=end):
                raise ValueError("missing or incorrect method evidence")
            sites = []
            for item in fact["evidence"]:
                pos = item["byteOffset"]
                if (item["role"] not in ("boxing", "unboxing") or ev.exact_node(file, pos["start"], pos["end"]) is None
                        or not start <= pos["start"] < pos["end"] <= end):
                    raise ValueError("invalid conversion evidence")
                sites.append(dict(role=item["role"], byteOffset=pos))
            counts = Counter(site["role"] for site in sites)
            if (fact["count"], fact["boxing"], fact["unboxing"]) != (len(sites), counts["boxing"], counts["unboxing"]):
                raise ValueError("conversion totals disagree with evidence")
        elif not fact["reasons"] or fact["evidence"] or {"count", "boxing", "unboxing"} & fact.keys():
            raise ValueError("partial or unexplained unknown")
        checks = []
        t0 = perf_counter_ns()
        for limit in limits:
            checked = describe(*args, contract=BoxingContract(file, node, limit))
            checks.append(checked.pop("comparison"))
            if checked != fact:
                raise ValueError("contract affected conversion labels")
        elapsed["checksNs"] += perf_counter_ns() - t0
        if _digest(unit.bindings.describe(node)) != symbols[-1]:
            raise ValueError("bindings changed")
        answers.append(dict(sites=sites, checks=checks, reasons=fact["reasons"]))
    return answers, _digest(symbols), elapsed


def run(mode, rows):
    queries = [(row["query"], [limit for limit, _ in row["limits"]]) for row in rows]
    if len({_digest(q) for q, _ in queries}) != len(rows):
        raise ValueError("duplicate query")
    answers, symbols, elapsed = _predict(mode, queries)
    scores, checks, counts = {}, Counter(), Counter()
    for row, answer in zip(rows, answers, strict=True):
        labels = row["labels"]
        if labels:
            counts.update(site["role"] for site in labels)
        for key in ("total", row["group"], "unknown" if labels is None else "nonzero" if labels else "zero"):
            group = scores.setdefault(key, Counter())
            group["methods"] += 1
            if mode == "baseline":
                group["bound" if answer["complete"] else "bindingUnknown"] += 1
            else:
                group["correct" if labels == answer["sites"] else "wrong"] += 1
        if mode == "measure":
            for (_, expected), actual in zip(row["limits"], answer["checks"], strict=True):
                checks[expected] += 1
                checks["correct" if actual == expected else "wrong"] += 1
    return dict(schema=1, mode=mode, querySha256=_digest(queries), oracleSha256=_digest(rows),
                symbolsSha256=symbols, predictionSha256=_digest(answers), scores=scores,
                sites=counts, comparisons=checks, timing=elapsed, answers=answers)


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
