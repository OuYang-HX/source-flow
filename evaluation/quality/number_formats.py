"""Prelabelled classroom byte-order and digit-text calls. No source execution."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns


_PY = "# 方格\r\ndef cells():\n    return @\n"
_JAVA = "// 方格\r\nclass Sheet { static int cells() { return @; } }\n"


def _label(value):
    # None is a definite rejected spelling. An unsupported call has its own
    # marker, so a refused conversion can never look like the integer zero.
    if value == "?":
        return "unknown", None
    return ("invalid", None) if value is None else ("value", str(value))


def _case(family, group, ext, call, fmt, value, required, expected, *, signed=False, layout=None):
    template = layout or (_PY if ext == "py" else _JAVA)
    prefix, suffix = template.split("@")
    query = ["sheet." + ext, prefix + call + suffix, len(prefix.encode()), len((prefix + call).encode())]
    actual, number = _label(value)
    labels = dict(status=actual, format=fmt, value=number)
    if family == "byte-order" and actual != "unknown":
        labels["signed"] = signed
    checks = []
    for requested, target in [(required, expected)] + ([(fmt, value)] if fmt is not None else []):
        status, desired = _label(target)
        if "unknown" in {actual, status}:
            comparison = "unknown"
        elif "invalid" in {actual, status}:
            comparison = "invalid"
        elif fmt == requested:
            comparison = "same-format"
        elif value == target:
            comparison = "same-value"
        else:
            comparison = "different-value"
        checks.append([requested, status, desired, comparison])
    return dict(family=family, group=group, query=query, labels=labels, checks=checks)


def _bytes():
    # Independent two-column place-value table. Each pair has unsigned
    # big/little results, then signed big/little results.
    for pair, big, little, signed_big, signed_little in (
        ("0000", 0, 0, 0, 0), ("0001", 1, 256, 1, 256), ("0102", 258, 513, 258, 513),
        ("0a0a", 2570, 2570, 2570, 2570), ("ff00", 65280, 255, -256, 255),
        ("0080", 128, 32768, 128, -32768), ("8001", 32769, 384, -32767, 384),
        ("fffe", 65534, 65279, -2, -257), ("ffff", 65535, 65535, -1, -1),
    ):
        raw = rf"b'\x{pair[:2]}\x{pair[2:]}'"
        for signed, a, b in ((False, big, little), (True, signed_big, signed_little)):
            suffix = ", signed=True" if signed else ""
            for order, actual, other, desired in (("big", a, "little", b), ("little", b, "big", a)):
                call = f"int.from_bytes({raw}, '{order}'{suffix})"
                yield _case("byte-order", "pair", "py", call, order, actual, other, desired, signed=signed)
    for arguments, fmt, actual, order, target, signed in (
        ("b'AB'", "big", 16706, "little", 16961, False),
        (r"b'\x03', byteorder='little'", "little", 3, "big", 3, False),
        (r"b'\xfe', signed=True", "big", -2, "little", -2, True),
        (r"b'\x80\x04', signed=True, byteorder='big'", "big", -32764, "little", 1152, True),
        (r"b'\x02\x01\x00', byteorder='little', signed=False", "little", 258, "big", 131328, False),
        (r"b'\x01" + r"\x00" * 7 + "'", "big", 2 ** 56, "little", 1, False),
        ("b'" + r"\xFF" * 8 + "', 'little'", "little", 2 ** 64 - 1, "big", 2 ** 64 - 1, False),
        (r"b'\x01', 'other'", None, None, "big", 1, False),
    ):
        yield _case("byte-order", "arguments", "py", f"int.from_bytes({arguments})", fmt, actual,
                    order, target, signed=signed)
    for argument in ("payload, 'big'", "b'AB', order", "b'AB', signed=1", "b''", "b'123456789'",
                     r"b'\101'", "bytes([1, 2])", "b'A' + b'B'", "*parts"):
        yield _case("byte-order", "unsupported", "py", f"int.from_bytes({argument})",
                    None, "?", "little", "?")
    for layout in ("def cells(int):\n    return @\n", "def int():\n    return @\n", "int = 1\n@\n"):
        yield _case("byte-order", "shadow", "py", "int.from_bytes(b'AB', 'big')",
                    None, "?", "little", "?", layout=layout)


def _digits():
    for lang in ("py", "java"):
        name = "int" if lang == "py" else "Integer.parseInt"
        # Each row supplies both readings directly. No host int parser is an oracle.
        for text, base, value, target, expected in (
            ("010", None, 10, 8, 8), ("17", None, 17, 8, 15),
            ("32", 10, 32, 8, 26), ("-101", 10, -101, 2, -5), ("+19", 10, 19, 16, 25),
            ("20", 10, 20, 3, 6), ("99", 10, 99, 16, 153), ("12", 10, 12, 36, 38),
            ("0007", 10, 7, 8, 7), ("-0", None, 0, 2, 0), ("1", 10, 1, 36, 1),
            ("17", 8, 15, 10, 17), ("101", 2, 5, 10, 101), ("+f", 16, 15, 36, 15),
            ("1Z", 36, 71, 10, None), ("89", 8, None, 10, 89), ("21", 10, 21, 2, None),
            ("-", None, None, 16, None), ("", 2, None, 10, None), ("1 0", 10, None, 8, None),
            ("0x12", 16, 18 if lang == "py" else None, 10, None),
            ("0b11", 2, 3 if lang == "py" else None, 16, 2833),
            ("-0O17", 8, -15 if lang == "py" else None, 10, None),
            ("  12 ", 10, 12 if lang == "py" else None, 8, 10 if lang == "py" else None),
            ("1", 1, None, 2, 1), ("3", 37, None, 10, 3),
            ("0" * 32, 2, 0, 10, 0),
            ("1" * 32, 2, 2 ** 32 - 1 if lang == "py" else None, 10,
             (10 ** 32 - 1) // 9 if lang == "py" else None),
        ):
            tail = "" if base is None else f", {base}"
            fmt = 10 if base is None else base if 2 <= base <= 36 else None
            yield _case("radix", "text", lang, f'{name}("{text}"{tail})', fmt, value, target, expected)
        for raw in ('"1" + "1", 2', '"9", mode', '"１２", 10', '"1_0", 10', '"' + "1" * 33 + '", 2'):
            yield _case("radix", "unsupported", lang, f"{name}({raw})", None, "?", 8, "?")
    for text, base, value, expected in (
        ("2147483647", 10, 2147483647, None), ("2147483648", 10, None, None),
        ("-2147483648", 10, -2147483648, None), ("-2147483649", 10, None, None),
        ("7fffffff", 16, 2147483647, None), ("80000000", 16, None, 80000000),
        ("-80000000", 16, -2147483648, -80000000),
    ):
        call = f'java.lang.Integer.parseInt("{text}", {base})'
        yield _case("radix", "range", "java", call, base, value, 16 if base == 10 else 10, expected)
    yield _case("radix", "keyword", "py", "int('031', base=8)", 8, 25, 10, 31, layout="@\n")
    for call in ("int('010', 0)", "int('0x1', 0)", r"int('\x31', 8)", "int(f'12', 10)", "int(data)"):
        yield _case("radix", "unsupported", "py", call, None, "?", 8, "?")
    for layout in ("def cells(int):\n    return @\n", "def int():\n    return @\n",
                   "def cells(ｉｎｔ):\n    return @\n", "int = 8\n@\n",
                   "def cells():\n    return @\n    int = 8\n", "# coding: latin-1\n@\n"):
        yield _case("radix", "shadow", "py", "int('17')", None, "?", 8, "?", layout=layout)
    for layout in ("class Integer { int cell() { return @; } }",
                   "class Sheet { int cell(int Integer) { return @; } }",
                   "class Sheet { class Integer {} int cell() { return @; } }",
                   "import paint.Integer; class Sheet { int cell() { return @; } }"):
        yield _case("radix", "shadow", "java", 'Integer.parseInt("17")', None, "?", 8, "?", layout=layout)


def cases():
    yield from _bytes()
    yield from _digits()


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _predict(mode, queries):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if mode == "measure":
        from jstring.number_formats import NumberFormatContract, describe
    answers, baseline, times = [], [], Counter()
    for (file, source, start, end), requirements in queries:
        begin = perf_counter_ns()
        view = Inspector({file: source})
        ev = view.evaluator
        node = ev.exact_node(file, start, end)
        if not node or node.type not in {"call", "method_invocation"}:
            raise ValueError((file, start, end, ev.source_error(file)))
        unit = view._unit(enclosing(node), ev.language_of(file))
        flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
        previous = view.at(file, start, end, facts="value")["facts"]["value"]
        times["baselineNs"] += perf_counter_ns() - begin
        baseline.append(_digest(previous))
        if mode == "baseline":
            answers.append(dict(complete=previous["complete"], kind=previous.get("kind")))
            continue
        args = flow, file, node, unit
        begin = perf_counter_ns()
        fact = describe(*args)
        times["countNs"] += perf_counter_ns() - begin
        if describe(*args) != fact or "comparison" in fact:
            raise ValueError("unstable fact or unexpected contract")
        if fact["complete"]:
            if (fact["status"] not in {"value", "invalid"} or fact["reasons"] or not fact["assumptions"]
                    or fact["byteOffset"] != dict(start=start, end=end)):
                raise ValueError("missing evidence")
        elif fact["status"] != "unknown" or not fact["reasons"]:
            raise ValueError("unexplained unknown")
        if ("value" in fact) != (fact["status"] == "value"):
            raise ValueError("invalid observation")
        actual = {key: fact.get(key) for key in ("status", "format", "value")}
        if "signed" in fact:
            actual["signed"] = fact["signed"]
        checks = []
        begin = perf_counter_ns()
        for expected in requirements:
            checked = describe(*args, contract=NumberFormatContract(file, node, expected))
            checks.append([expected, checked.pop("expectedStatus"), checked.pop("expectedValue", None),
                           checked.pop("comparison")])
            if checked != fact:
                raise ValueError("comparison changed the observation")
        times["checksNs"] += perf_counter_ns() - begin
        if _digest(view.at(file, start, end, facts="value")["facts"]["value"]) != baseline[-1]:
            raise ValueError("existing value facts changed")
        answers.append(dict(family=fact.get("family"), labels=actual, checks=checks, reasons=fact["reasons"]))
    return answers, _digest(baseline), times


def run(mode, rows):
    queries = [(r["query"], [c[0] for c in r["checks"]]) for r in rows]
    if len({_digest(q) for q, _ in queries}) != len(rows):
        raise ValueError("duplicate selection")
    answers, baseline, times = _predict(mode, queries)
    scores, comparisons = {}, {}
    for row, answer in zip(rows, answers, strict=True):
        status, family = row["labels"]["status"], row["family"]
        for key in ("total", family, row["group"], status, row["query"][0]):
            counts = scores.setdefault(key, Counter())
            counts["calls"] += 1
            if mode == "baseline":
                counts["valueComplete" if answer["complete"] else "valueUnknown"] += 1
            else:
                match = (answer["labels"] == row["labels"] and
                         (status == "unknown" or answer["family"] == family))
                counts["correct" if match else "wrong"] += 1
        if mode == "measure":
            for check, actual in zip(row["checks"], answer["checks"], strict=True):
                result = comparisons.setdefault(family, Counter())
                result[check[-1]] += 1
                result["correct" if actual == check else "wrong"] += 1
    return dict(schema=1, mode=mode, querySha256=_digest(queries), oracleSha256=_digest(rows),
                baselineSha256=baseline, predictionSha256=_digest(answers), scores=scores,
                comparisons=comparisons, timing=times, answers=answers)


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
