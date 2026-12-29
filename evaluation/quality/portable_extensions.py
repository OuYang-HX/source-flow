"""Closed C and C++ extension probes using the independent bit-string oracle."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from .extension_oracle import Integer, _reference


def _integer(lang, bits, signed):
    prefix = "std::" if lang == "cpp" else ""
    return Integer(prefix + ("" if signed else "u") + f"int{bits}_t", bits, signed)


def _cast(lang, target, value):
    if lang == "cpp":
        return f"static_cast<{target}>({value})"
    return f"({target}){value}"


def _case(lang, group, layout, expression, source=None, target=None, value=None):
    prefix, suffix = layout.split("@")
    start = len(prefix.encode())
    query = ["palette." + lang, prefix + expression + suffix, start, start + len(expression.encode())]
    domain, labels, contracts = None, None, ()
    if source is not None:
        domain, labels, contracts = _reference(source, target, value)
        if not labels:
            raise ValueError("expected a typed widening operation")
        # Compute the original highest bit independently of the added bits.
        # For singleton and full-width domains, the endpoints cover all cases.
        sign_bits = set()
        preserved = set()
        for point in map(int, domain):
            sign_bits.add((point >> (source.bits - 1)) & 1)
            preserved.add(target.signed or point >= 0)
        labels.update(sourceHighBit="some" if len(sign_bits) == 2 else "all" if 1 in sign_bits else "none",
                      preservation="some" if len(preserved) == 2 else "all" if True in preserved else "none")
    return dict(group=group, query=query, domain=domain, labels=labels, contracts=list(contracts))


def _header(lang):
    return "#include <" + ("cstdint" if lang == "cpp" else "stdint.h") + ">\r\n// 色带\r\n"


def _named(lang, source, target, value=None, *, alternate=False):
    parameter = value is None
    args = f"{source.name} tone" if parameter else "void"
    prefix = _header(lang) + f"{target.name} shade({args}) {{\n"
    if not parameter:
        prefix += f"    {source.name} tone = {value};\n"
    layout = prefix + "    return @;\n}\n"
    expression = _cast("c" if alternate else lang, target.name, "tone")
    if source.bits >= target.bits:
        group = "equal-width" if source.bits == target.bits else "narrow"
        return _case(lang, group, layout, expression)
    group = "c-style-cpp" if alternate else "parameter" if parameter else "local"
    return _case(lang, group, layout, expression, source, target, value)


def cases():
    for lang in ("c", "cpp"):
        types = [_integer(lang, width, signed) for width in (8, 16, 32, 64) for signed in (True, False)]
        for source in types:
            for target in types:
                yield _named(lang, source, target)
                if source.bits < target.bits:
                    middle = 2 ** (source.bits - 1)
                    corners = (-middle, -1, 0, middle - 1) if source.signed else (0, middle - 1, middle, 2 * middle - 1)
                    for value in corners:
                        yield _named(lang, source, target, value)
        if lang == "cpp":
            for signed, value in ((True, -9), (True, 3), (False, 7), (False, 241)):
                yield _named(lang, _integer(lang, 8, signed), _integer(lang, 16, not signed), value, alternate=True)
        p = "std::" if lang == "cpp" else ""
        small, wide = p + "int8_t", p + "uint32_t"
        head, cast = _header(lang), _cast(lang, wide, "tone")
        function = f"{wide} shade({small} tone) {{ return @; }}\n"
        for source in ("char", "short", "unsigned int", p + "int_fast8_t", p + "int_least8_t"):
            yield _case(lang, "width", head + f"{wide} shade({source} tone) {{ return @; }}\n", cast)
        for dest in ("long", "unsigned long long", p + "intmax_t"):
            yield _case(lang, "width", head + f"{dest} shade({small} tone) {{ return @; }}\n",
                        _cast(lang, dest, "tone"))
        for before in ("", head.replace("<", '"').replace(">", '"'),
                       head + "#define CELL 2\n", head + "int level(void) { return 1; }\n"):
            yield _case(lang, "header", before + function, cast)
        for body in (f"{small} tone = 128;", f"{p}uint8_t tone = -1;", f"{small} tone;",
                     f"{small} tone = 1; tone = 3;", f"{small} tone = 1 + 2;",
                     f"{small} tone = 1; if (tone) return 0;"):
            yield _case(lang, "source", head + f"{wide} shade(void) {{ {body} return @; }}\n", cast)
        for value in ("-4", "tone + 1"):
            yield _case(lang, "operand", head + function, _cast(lang, wide, value))
        yield _case(lang, "scope", head + f"{wide} shade({small} tone) {{ return @ + 1; }}\n", cast)
        yield _case(lang, "scope", head + f"{p}int32_t shade({small} tone) {{ return @; }}\n", cast)
        yield _case(lang, "budget", head + function, _cast(lang, wide, "(" * 20 + "tone" + ")" * 20))


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _predict(mode, queries):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls
    if mode != "baseline":
        from jstring.portable_extensions import compare, describe
    observations, old, times = [], [], Counter()
    for file, source, start, end in queries:
        begin = perf_counter_ns()
        view = Inspector({file: source})
        ev = view.evaluator
        node = ev.exact_node(file, start, end)
        # The unchanged C non-atomic operand control selects the enclosing
        # sum. Retain it at the registered span and require an abstention.
        if node is None:
            raise ValueError((file, start, end, ev.source_error(file)))
        unit = view._unit(enclosing(node), ev.language_of(file))
        args = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit), file, node, unit
        anchor = file, start, end
        previous = view.at(*anchor, facts="conversions")["facts"]["conversions"]
        times["setupNs"] += perf_counter_ns() - begin
        old.append(_digest(previous))

        def ask():
            if mode == "measure":
                return describe(*args)
            return view.at(*anchor, facts="extensions")["facts"]["extensions"]

        begin = perf_counter_ns()
        fact = ask()
        times["queryNs"] += perf_counter_ns() - begin
        if _digest(fact) != _digest(ask()):
            raise ValueError("unstable observation")
        if fact.get("byteOffset") != dict(start=start, end=end) or type(fact.get("complete")) is not bool:
            raise ValueError("invalid selection evidence")
        if not isinstance(fact.get("reasons"), list) or bool(fact["reasons"]) == fact["complete"]:
            raise ValueError("inconsistent completion")
        if not fact["complete"] and any(k in fact for k in ("extension", "highOnes", "sourceHighBit")):
            raise ValueError("unsupported partial bit claim")
        if fact["complete"] and (not fact.get("assumptions") or not fact.get("evidence")):
            raise ValueError("missing type evidence")
        if old[-1] != _digest(view.at(*anchor, facts="conversions")["facts"]["conversions"]):
            raise ValueError("existing conversion observation changed")
        effects = [] if mode == "baseline" else [compare(fact, key) for key in ("zero", "sign")]
        observations.append(dict(fact=fact, effects=effects))
    return observations, _digest(old), times


def run(mode, rows):
    queries = [r["query"] for r in rows]
    if len({_digest(q) for q in queries}) != len(rows):
        raise ValueError("duplicate selection")
    answers, prior, times = _predict(mode, queries)
    scores, effects = {}, {}
    for row, answer in zip(rows, answers, strict=True):
        labels, fact = row["labels"], answer["fact"]
        if labels is None:
            status = "unexpected" if fact["complete"] else "abstained"
        elif not fact["complete"]:
            status = "unknown"
        elif all(type(fact.get(k)) is type(v) and fact[k] == v for k, v in labels.items()):
            status = "exact"
        else:
            status = "wrong"
        for key in ("total", row["query"][0], row["group"], "widen" if labels else "control"):
            count = scores.setdefault(key, Counter())
            count["selections"] += 1
            count[status] += 1
        if mode != "baseline":
            if labels is None and answer["effects"] != ["unknown", "unknown"]:
                raise ValueError("unproven contract result")
            for check, outcome in zip(row["contracts"], answer["effects"] if labels else (), strict=True):
                count = effects.setdefault(check["effect"], Counter())
                count["correct" if status == "exact" and check["effect"] == outcome else "unconfirmed"] += 1
    return dict(schema=1, mode=mode, querySha256=_digest(queries), oracleSha256=_digest(rows),
                conversionsSha256=prior, predictionSha256=_digest(answers), scores=scores,
                effects=effects, timing=times, answers=answers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("freeze", "baseline", "measure", "public"), required=True)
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
