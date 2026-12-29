"""Literal representation labels generated without converting through a host float."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal, localcontext
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


_LAYOUT = {
    "java": "class Grid { void size() { var gap = @; } }",
    "js": "const gap = @;",
    "ts": "const gap: number = @;",
    "tsx": "let gap: number = @;",
    "ets": "let gap: number = @;",
    "rs": "fn grid() { let gap = @; }",
    "go": "package grid\nconst gap = @\n",
    "py": "gap = @\n",
    "c": "int grid(void) { return @; }",
    "cpp": "int grid() { return @; }",
    "sql": "SELECT @;",
}


def _case(ext, token, expected, template=None):
    left, right = (template or _LAYOUT[ext]).split("@")
    start = len(left.encode())
    return dict(query=["grid." + ext, left + token + right, start, start + len(token.encode())],
                expected=expected)


def _real(ext, token, bits, label):
    template = f"package grid\nvar gap float{bits} = @\n" if ext == "go" else None
    return _case(ext, token, dict(kind="decimal", format=f"binary{bits}",
                                  exact=label == "exact", reasonCode=label), template)


def _edges(bits):
    # Construct points and halfway cases from format definitions, independently
    # of the predictor. Decimal precision suffices for the full subnormal tail.
    with localcontext() as context:
        context.prec = 1400
        if bits == 32:
            quantum, normal = Decimal(2) ** -149, Decimal(2) ** -126
            end, step = Decimal(2) ** 128, Decimal(2) ** 104
        else:
            quantum, normal = Decimal(2) ** -1074, Decimal(2) ** -1022
            end, step = Decimal(2) ** 1024, Decimal(2) ** 971
        for point, answer in (
            (quantum / 2, "belowQuantum"), (quantum, "exact"), (quantum * 2, "exact"),
            (quantum * Decimal("1.5"), "precision"), (normal - quantum, "exact"),
            (normal, "exact"), (normal + quantum, "exact"), (end - step * 2, "exact"),
            (end - step * Decimal("1.5"), "precision"), (end - step, "exact"), (end, "overflow"),
        ):
            text = format(point, "f")
            yield text if "." in text else text + ".0", answer


def cases():
    for ext in _LAYOUT:
        for token, radix, value in (("42", 10, 42), ("0x2A", 16, 42),
                                    ("0", 8 if ext in {"c", "cpp"} else 10, 0)):
            yield _case(ext, token, dict(kind="integer", radix=radix, value=value))
    for extensions, entries in (
        ("java go c cpp", (("010", 8, 8), ("052", 8, 42))),
        ("sql rs", (("010", 10, 10), ("052", 10, 52))),
        ("js ts tsx ets py rs go", (("0o52", 8, 42),)),
        ("java js ts tsx ets py rs go cpp", (("0b101010", 2, 42),)),
        ("java js ts tsx py go", (("1_024", 10, 1024), ("0xFF_FF", 16, 65535))),
        ("java", (("42L", 10, 42), ("0x80000000", 16, -2147483648), ("0xffff_ffff", 16, -1),
                  ("0xffffffffL", 16, 4294967295), ("0xffffffffffffffffL", 16, -1))),
        ("go py", (("0x_FF", 16, 255), ("0B110", 2, 6))),
        ("rs", (("42i8", 10, 42), ("0xffu8", 16, 255), ("0xFF32u16", 16, 65330),
                ("0b11_u16", 2, 3), ("127", 10, 127))),
        ("c cpp", (("42U", 10, 42), ("0X2aL", 16, 42))),
        ("js ts py sql", (("9007199254740991", 10, 9007199254740991),)),
    ):
        for ext in extensions.split():
            for token, radix, value in entries:
                yield _case(ext, token, dict(kind="integer", radix=radix, value=value))
    for bits in (32, 64):
        targets = [("java", "f" if bits == 32 else ""), ("rs", f"f{bits}"), ("go", "")]
        if bits == 64:
            targets += [(ext, "") for ext in ("js", "ts", "tsx", "ets", "sql")]
        gap = "16777217.0" if bits == 32 else "9007199254740993.0"
        next_point = "16777218.0" if bits == 32 else "9007199254740994.0"
        for ext, suffix in targets:
            for text, answer in (
                ("0.0", "exact"), ("0.125", "exact"), ("2.50e-1", "exact"), ("1e+3", "exact"),
                ("0.1", "nonDyadic"), ("0.2", "nonDyadic"), ("105e-3", "nonDyadic"),
                (gap, "precision"), (next_point, "exact"),
            ):
                yield _real(ext, text + suffix, bits, answer)
        for token, label in _edges(bits):
            yield _real("java" if bits == 32 else "js", token + ("F" if bits == 32 else ""), bits, label)
    for ext, text, width, answer in (
        ("java", "2F", 32, "exact"), ("java", "2D", 64, "exact"), ("java", ".5f", 32, "exact"),
        ("java", "16777217.0", 64, "exact"), ("java", "1_024.125D", 64, "exact"),
        ("rs", "2f32", 32, "exact"), ("rs", "2.5_f64", 64, "exact"),
        ("js", "1_024.125", 64, "exact"), ("js", "1e400", 64, "overflow"),
        ("js", "1e-400", 64, "belowQuantum"), ("js", "0e-1200", 64, "exact"),
        ("sql", "3.14", 64, "nonDyadic"),
    ):
        yield _real(ext, text, width, answer)
    for ext, text in (
        ("go", "0.125"), ("rs", "0.125"), ("c", "0.125f"), ("cpp", "0.125"), ("py", "0.125"),
        ("js", "1e1201"), ("js", "1e-999999"), ("java", "1." + "0" * 1200),
        ("js", "9007199254740993"), ("sql", "9223372036854775807"), ("java", "2147483648"),
        ("rs", "256u8"), ("rs", "128i8"), ("rs", "42usize"), ("ts", "42n"), ("js", "010"),
        ("ets", "010"), ("java", "0o27"), ("py", "010"), ("py", "17L"), ("sql", "0b11"),
        ("c", "0129"), ("sql", "1_024"), ("c", "0b11"), ("js", "1 + 2"), ("py", "-3"),
        ("sql", "'42'"), ("ts", "gap"), ("java", "true"), ("cpp", "3.14_px"),
    ):
        yield _case(ext, text, None)
    for ext, template, text in (
        ("ts", "type Width = @;", "2.0"), ("tsx", "type Width = @;", "2"),
        ("js", "const grid = {@: 0};", "2"), ("ets", "let width = @;", "0.125"),
        ("rs", "fn grid() { layout!(@); }", "2"), ("py", "def grid(x: @): pass\n", "2"),
        ("go", "package grid\ntype float32 float64\nvar gap float32 = @\n", "0.125"),
        ("go", "package grid\nvar gap = @\n", "0.125"),
        ("cpp", "auto gap = @_px;", "42"),
    ):
        yield _case(ext, text, None, template)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _measure(mode, queries):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.scalar import scalar
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if mode == "representation":
        from jstring.representation import describe

    def ask():
        return scalar(node, lang) if mode == "baseline" else describe(flow, file, node, unit)

    answers, cold, warm = [], 0, 0
    for file, source, start, end in queries:
        t0 = perf_counter_ns()
        view = Inspector({file: source})
        ev = view.evaluator
        node = ev.exact_node(file, start, end)
        if not node or ev.source_error(file) or node.byte_range != (start, end):
            raise ValueError("invalid input or unavailable selection")
        lang = ev.language_of(file)
        unit = view._unit(enclosing(node), lang)
        flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
        answer = ask()
        t1 = perf_counter_ns()
        repeat = ask()
        t2 = perf_counter_ns()
        cold += t1 - t0
        warm += t2 - t1
        if answer != repeat:
            raise ValueError("unstable answer")
        if mode == "representation":
            if answer["complete"]:
                sites = {s["role"]: s for s in answer["evidence"]}
                if answer["reasons"] or sites["literal"]["byteOffset"] != dict(start=start, end=end):
                    raise ValueError("incorrect literal evidence")
                if any(s["file"] != file for s in sites.values()):
                    raise ValueError("misplaced evidence")
                answer = {k: v for k, v in answer.items() if k not in {"complete", "reasons", "evidence"}}
            else:
                if not answer["reasons"] or answer["kind"] != "unknown" or (
                        {"value", "exact", "format", "radix"} & answer.keys()):
                    raise ValueError("unexplained or partial prediction")
                answer = None
        answers.append(answer)
    return answers, cold, warm


def run(mode, rows):
    queries = [r["query"] for r in rows]
    if len({_digest(q) for q in queries}) != len(queries):
        raise ValueError("duplicate input")
    answers, cold, warm = _measure(mode, queries)
    scores = {}
    for row, answer in zip(rows, answers, strict=True):
        expected = row["expected"]
        if expected is None:
            groups = ("control",)
        else:
            ext = row["query"][0].split(".")[-1]
            groups = ("labelled", ext, expected["kind"])
            groups += ((expected["format"], expected["reasonCode"]) if "format" in expected
                       else ("base" + str(expected["radix"]),))
        for group in groups:
            count = scores.setdefault(group, Counter())
            count["queries"] += 1
            if mode == "baseline":
                if answer["complete"] and answer["kind"] in {"integer", "float"}:
                    count["scalar"] += 1
                    if expected and expected["kind"] == "integer":
                        if type(answer["value"]) is int and answer["value"] == expected["value"]:
                            count["matchingValue"] += 1
                        else:
                            count["differentValue"] += 1
                else:
                    count["noScalar"] += 1
            elif answer is None:
                count["unknown"] += 1
            elif expected is None:
                count["answered"] += 1
            else:
                count["correctFact" if _digest(answer) == _digest(expected) else "wrongFact"] += 1
    return dict(schema=1, mode=mode, inputSha256=_digest(queries), oracleSha256=_digest(rows),
                predictionSha256=_digest(answers), scores=scores, answers=answers, coldNs=cold, warmNs=warm)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=("freeze", "baseline", "representation"), required=True)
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
