"""Independent C11 classroom labels. Only the source-neutral location scorer is shared."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from .argument_origins import inventory, score


def cases():
    """Caller parameters are a, b, c, ... by order. Each ~k:3~ marks one fixed origin."""
    rows = []
    file = "Grid.c"

    def register(key, expected, observed, verdict, values, *, kind="int", prefix="", suffix="",
                 names=("r", "s"), guard=False, other="", header="", result="void", variadic=False):
        if len(expected) != len(values) or observed is not None and len(observed) != len(expected):
            raise ValueError("source role count")
        source = "// 坐标\n" + header
        points = {}

        def location():
            offset = len(source.encode())
            return dict(file=file, line=source.count("\n") + 1, byteOffset=dict(start=offset, end=offset))

        def append(value, name=None):
            nonlocal source
            if name:
                if name in points:
                    raise ValueError("duplicate point")
                points[name] = location()
            for i, part in enumerate(value.split("~")):
                if i % 2:
                    label, literal = part.split(":", 1)
                    append(literal, label)
                else:
                    source += part
            if name:
                points[name]["byteOffset"]["end"] = len(source.encode())

        append("static " + result + " ")
        append("stamp", "target")
        append("(")
        for i, label in enumerate("xyzw"[:len(expected)]):
            append((", " if i else "") + kind + " ")
            append(label, f"parameter{i}")
        append((", ..." if variadic else "") + ") {" + ("return 0;" if result != "void" else "") + "}\n")
        append("static " + result + " ")
        append("frame", "caller")
        append("(")
        for i, label in enumerate(names):
            append((", " if i else "") + kind + " ")
            append(label, chr(97 + i))
        append((", int use" if guard else "") + other + ") {\n    " + prefix)
        if result != "void":
            append("return ")
        site = location()
        append("stamp(")
        for i, expr in enumerate(values):
            append(", " if i else "")
            append(expr, f"argument{i}")
        append(")")
        site["byteOffset"]["end"] = len(source.encode())
        append("; " + suffix + "\n}\n")
        keys = (set(expected) | set(observed or "")) - {"?"}
        rows.append(dict(file=file, key=key, group=group, source=source, call=site,
                         target=points["target"], caller=points["caller"],
                         parameters=[points[f"parameter{i}"] for i in range(len(expected))],
                         arguments=[points[f"argument{i}"] for i in range(len(expected))],
                         origins={name: points[name] for name in sorted(keys)},
                         expected=expected, observed=observed, verdict=verdict))

    group = "variable-c"
    triple = ("r", "s", "t")
    register("first-in-both", "ab", "aa", "duplicate", ("r", "r"))
    register("second-in-both", "ab", "bb", "duplicate", ("s", "s"), kind="unsigned int")
    register("first-by-agreement", "aa", "aa", "matched", ("r", "(r)"), kind="char")
    register("separate-last", "aaa", "aab", "different", ("r", "r", "s"))
    register("increased-count", "abb", "bbb", "duplicate", ("s", "s", "s"), kind="long int")
    register("one-extra", "abc", "aba", "duplicate", ("r", "s", "r"), names=triple)
    register("unused-choice", "ac", "ab", "different", ("r", "s"), names=triple)
    register("fourth-role", "ac", "ad", "different", ("r", "v"), names=(*triple, "v"))
    register("unused-agreed", "ac", "ac", "matched", ("r", "t"), names=triple)
    register("two-unrelated", "ab", "cd", "different", ("t", "v"), names=(*triple, "v"), kind="double")
    register("duplicate-unrelated", "ab", "cc", "duplicate", ("t", "t"), names=triple, kind="float")
    register("saved-before-change", "ab", "ab", "matched", ("line", "s"), prefix="int line=r; r=s; ")
    register("carrier-replaced", "ab", "bb", "duplicate", ("line", "s"), prefix="int line=r; line=s; ")
    register("after-observation", "ab", "cb", "different", ("line", "s"), names=triple,
             prefix="int line=t; ", suffix="line=r;")
    register("block-local", "ab", "bb", "duplicate", ("line", "s"),
             prefix="int line=r; {int r=s; line=r;} ")
    register("restored-outer", "ab", "ab", "matched", ("r", "s"), prefix="{int r=s; int line=r;} ")
    register("boolean-carrier", "ab", "cb", "different", ("v", "s"), names=triple, kind="_Bool",
             prefix="_Bool v=t; ")
    register("agreed-reuse", "aba", "aba", "matched", ("r", "s", "hold"), prefix="const int hold=r; ")

    group = "order-c"
    register("straight", "ab", "ab", "matched", ("r", "s"))
    register("opposite", "ab", "ba", "permuted", ("s", "r"))
    register("role-assignment", "ba", "ba", "matched", ("y", "x"), names=("x", "y"))
    register("cycle-three", "abc", "bca", "permuted", ("s", "t", "r"), names=triple)
    register("cycle-four", "abcd", "dcba", "permuted", ("v", "t", "s", "r"), names=(*triple, "v"))
    register("duplicate-permutation", "aab", "baa", "permuted", ("s", "r", "r"))
    register("prior-exchange", "ab", "ba", "permuted", ("r", "s"), prefix="int keep=s; s=r; r=keep; ")
    register("const-roles", "ab", "ab", "matched", ("p", "q"), prefix="const int p=r,q=s; ")
    register("two-copies", "ab", "ba", "permuted", ("upper", "r"),
             prefix="unsigned first=s; unsigned upper=first; ", kind="unsigned int")
    register("same-source", "ab", "ba", "permuted", ("m", "r"), guard=True,
             prefix="int m; if(use){m=s;}else{m=s;} ")
    register("parentheses", "ab", "ab", "matched", ("(r)", "((s))"), kind="short int")
    register("direct-return", "ab", "ba", "permuted", ("(s)", "r"), result="int")

    group = "fixed-c"
    register("origin-zero", "kb", "kb", "matched", ("~k:0~", "s"))
    register("portable-limit", "ak", "ak", "matched", ("r", "~k:32767~"))
    register("same-value", "ak", "al", "different", ("r", "cell"), prefix="int cell=~k:4~;cell=~l:4~; ")
    register("equal-but-swapped", "kl", "lk", "permuted", ("m", "n"),
             prefix="const int n=~k:3~,m=~l:3~; ")
    register("local-twice", "ak", "kk", "duplicate", ("u", "v"), prefix="const int u=~k:2~;int v=u; ")
    register("copy-then-change", "ka", "ka", "matched", ("v", "r"), prefix="int u=~k:7~; int v=u; u=s; ")
    register("literal-into-parameter", "kb", "kb", "matched", ("r", "s"), prefix="r=~k:1~; ")
    register("locally-selected", "ka", "ak", "permuted", ("r", "u"), prefix="int u;u=(~k:9~); ")

    group = "open-c"
    register("choice", "ab", "?b", "unknown", ("v", "s"), prefix="int v=r;if(use)v=s; ", guard=True)
    register("arms", "ab", "a?", "unknown", ("r", "v"), prefix="int v;if(use)v=s;else v=r; ", guard=True)
    register("calculated", "ab", "b?", "unknown", ("s", "r+0"))
    register("conditional", "ab", "?b", "unknown", ("use?s:r", "s"), guard=True)
    register("expression-copy", "ab", "a?", "unknown", ("r", "v"), prefix="int v=s^0; ")
    register("cast", "ab", "?b", "unknown", ("(int)r", "s"))
    register("converted", "ab", "a?", "unknown", ("r", "n"), other=", short n")
    register("unsigned-literal", "ab", "?a", "unknown", ("0U", "r"))
    register("out-of-model", "ab", "a?", "unknown", ("r", "32768"))
    register("both-computed", "ab", "??", "unknown", ("r|0", "s&1"))
    register("macro", "ab", None, "unknown", ("R", "s"), header="#define R r\n")
    register("indirect", "ab", None, "unknown", ("r", "s"), other=", void (*stamp)(int,int)")
    register("addresses", "ab", None, "unknown", ("s", "r"), kind="const int *")
    register("variadic", "ab", None, "unknown", ("r", "s"), variadic=True)
    register("persistent", "ab", None, "unknown", ("r", "u"), prefix="static int u=0; ")
    return rows


def _query(row, baseline):
    from jstring import Inspector
    from jstring.dataflow import DataFlow
    from jstring.structure import enclosing
    from jstring.typed_calls import TypedCalls

    file = row["file"]
    view = Inspector({file: row["source"]})
    ev = view.evaluator

    def select(point):
        offsets = point["byteOffset"]
        node = ev.exact_node(file, offsets["start"], offsets["end"])
        if node is None:
            raise ValueError("missing C source anchor")
        return node

    call, target = select(row["call"]), select(row["target"])
    unit = view._unit(enclosing(call), "c")
    resolver = TypedCalls(ev, unit_for=view._unit)
    flow = DataFlow(ev, resolver, view._unit)
    formals = tuple(map(select, row["parameters"]))
    if baseline:
        from jstring import arguments, arity
        from jstring.direct_calls import Unresolved, _c_function

        try:
            result = resolver.resolve(file, call)
            direct = ("bound" if result.file == file and _c_function(result.unit) == target
                      and result.params == formals and result.arguments == tuple(map(select, row["arguments"]))
                      else "different")
        except Unresolved:
            direct = "unknown"
        return dict(direct=direct, reaching="available" if not unit.reaching.reasons else "unknown",
                    arity=arity.describe(resolver, file, call, unit)["contract"],
                    types=arguments.describe(flow, file, call, unit)["status"])

    from jstring.argument_origins import OriginContract
    from jstring.c_argument_origins import describe

    sources = tuple(select(row["origins"][key]) for key in row["expected"])
    rule = OriginContract(file, call, target, tuple(zip(formals, sources, strict=True)))
    plain = describe(flow, file, call, unit)
    checked = describe(flow, file, call, unit, contract=rule)
    if describe(flow, file, call, unit) != plain:
        raise ValueError("a comparison changed the default facts")
    return dict(plain=plain, contract=checked)


def run(*, baseline=False):
    rows, details, grades = cases(), [], {}
    known_slots = Counter()
    keys = ("arity", "types", "direct", "reaching") if baseline else ("plain", "contract")
    start = perf_counter_ns()
    for row in rows:
        group = grades.setdefault(row["group"], {key: Counter() for key in keys})
        record = dict(group=row["group"], key=row["key"])
        try:
            record.update(_query(row, baseline))
            for key in keys:
                if baseline:
                    grade = record[key]
                else:
                    grade, count = score(row, record[key], key == "contract")
                    known_slots[key] += count
                record[key + "Grade"] = grade
        except Exception as exc:
            record["exception"] = type(exc).__name__
            for key in keys:
                record[key + "Grade"] = "error"
        for key in keys:
            group[key][record[key + "Grade"]] += 1
        details.append(record)
    elapsed = (perf_counter_ns() - start) / 1e6
    return dict(inventory=inventory(rows), rows=details, grades=grades, knownSlots=known_slots,
                elapsedMs=round(elapsed, 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("inventory", "baseline", "candidate"), default="inventory")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = (dict(inventory=inventory(cases())) if args.mode == "inventory" else run(baseline=args.mode == "baseline"))
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(cases() if args.mode == "inventory" else report, stream, indent=2, sort_keys=True)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, sort_keys=True))
