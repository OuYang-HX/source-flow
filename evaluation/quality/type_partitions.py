"""Hand type partitions. Static source selections only, no execution of fixtures."""

from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
from time import process_time_ns

PY = ("bool", "int", "float", "str", "bytes", "NoneType")
JS = ("number", "string", "boolean", "null", "undefined", "bigint", "symbol")
ETS = JS[:5]


def encode(x):
    return (json.dumps(x, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode()


def _position(data, start, end):
    return dict(line=data[:start].count(b"\n") + 1, byteOffset=dict(start=start, end=end))


def _markup(s):
    data = bytearray()
    stack = []
    anchors = {}
    for part in re.split(r"(«[A-Za-z]|»)", s):
        if part.startswith("«"):
            stack.append((part[-1], len(data)))
        elif part == "»":
            key, start = stack.pop()
            assert key not in anchors
            anchors[key] = _position(data, start, len(data))
        else:
            data.extend(part.encode())
    assert not stack
    return data.decode(), anchors


def cases():
    rows = []

    def add(
        lang,
        label,
        expression,
        axes,
        answer=None,
        probes=(),
        *,
        accepted=None,
        names=None,
        hints=None,
        lead="",
        head=None,
        custom=None,
        group=None,
        mode="normal",
        options=None,
        reason=None,
    ):
        py = lang == "py"
        names = names or list("vwxyr"[: len(axes)])

        def parameter(index, name):
            if lang == "js":
                return name
            if hints is not None:
                sort = hints[index]
            else:
                sort = "" if py else " | ".join(axes[index]) if lang == "ets" else "unknown"
            return name + (": " + sort if sort else "")

        params = ", ".join(parameter(i, s) for i, s in enumerate(names))
        if head is not None:
            params = head
        annotated = "«X" + expression + "»"
        if custom is not None:
            fn = custom.replace("EXPRESSION", annotated)
        elif py:
            fn = f"def shade({params}) -> bool:\n    return {annotated}"
        else:
            result = "" if lang == "js" else ": boolean"
            fn = f"function shade({params}){result} {{\n  return {annotated};\n}}"
        src, loc = _markup(("#" if py else "//") + " 色紙\n" + lead + "«F" + fn + "»\n")
        selection, expr = loc.pop("F"), loc.pop("X")
        truth = None
        if answer is not None:
            n = len(answer)
            points = list(product(*axes))
            assert n == len(points) and not set(answer) - set("01")
            assert len(probes) == len(loc)
            seen = []
            for i, (kind, indices, yes, reach) in enumerate(probes):
                mark = loc[chr(97 + i)]
                reach = reach or "1" * n
                assert len(yes) == len(reach) == n and not set(yes + reach) - set("01")
                assert all(a <= b for a, b in zip(yes, reach))
                seen.append(dict(kind=kind, axes=indices, trueBits=yes, reachedBits=reach, **mark))

            def first(bit):
                return list(points[answer.index(bit)]) if bit in answer else None

            diff = None
            if accepted is not None:
                assert len(accepted) == n
                extra = [list(t) for t, y, p in zip(points, answer, accepted) if y == "1" and p == "0"]
                missing = [list(t) for t, y, p in zip(points, answer, accepted) if y == "0" and p == "1"]
                diff = dict(
                    matches=answer == accepted,
                    extraCount=len(extra),
                    missingCount=len(missing),
                    extraWitness=next(iter(extra), None),
                    missingWitness=next(iter(missing), None),
                )
            decls = []
            data = src.encode()
            last = selection["byteOffset"]["start"]
            for i, name in enumerate(names):
                # Anchors are written independently of the syntax frontend.
                m = re.compile(rb"\b" + name.encode() + rb"\b").search(
                    data, last, expr["byteOffset"]["start"]
                )
                assert m
                decls.append(
                    dict(index=i, declaration=_position(data, m.start(), m.end()), types=list(axes[i]))
                )
                last = m.end()
            truth = dict(
                inputs=n,
                trueBits=answer,
                falseBits="".join("1" if c == "0" else "0" for c in answer),
                counts=dict(true=answer.count("1"), false=answer.count("0")),
                trueWitness=first("1"),
                falseWitness=first("0"),
                acceptance=diff,
                parameters=decls,
                probes=seen,
                verdict=(
                    "always-true" if "0" not in answer else "always-false" if "1" not in answer else "mixed"
                ),
            )
        rows.append(
            dict(
                key=lang + "-" + label,
                file="Paper." + lang,
                text=src,
                expression=expr,
                function=selection,
                axes=axes,
                accepted=accepted,
                mode=mode,
                options=options or {},
                reason=reason,
                truth=truth,
                group=group or ("modeled" if truth else "guard"),
            )
        )

    def atom(lang, key, expr, axis, bits, kind, **opts):
        add(lang, key, "«a" + expr + "»", [axis], bits, [(kind, [0], bits, None)], **opts)

    atom("py", "exact-int", "type(v) is int", PY, "010000", "exact-type", accepted="010000")
    atom("py", "instance-int", "isinstance(v, int)", PY, "110000", "instance", accepted="010000")
    atom("py", "exact-bool", "type(v) is bool", PY, "100000", "exact-type", accepted="110000")
    atom("py", "instance-bool", "isinstance(v, bool)", PY, "100000", "instance", accepted="010000")
    atom("py", "tuple", "isinstance(v, (int, str))", PY, "110100", "instance")
    atom("py", "pair-with-none", "isinstance(v, (bytes, type(None)))", PY, "000011", "instance")
    atom("py", "exact-null", "type(v) is type(None)", PY, "000001", "exact-type")
    atom("py", "null", "v is None", PY, "000001", "none")
    atom("py", "null-reverse", "None is not v", PY, "111110", "none")
    atom("py", "exact-float", "type(v) is not float", PY, "110111", "exact-type", hints=["object"])
    atom("py", "reordered", "isinstance(v, int)", ("str", "int", "NoneType", "bool"), "0101", "instance")
    atom("py", "none-allowed", "type(v) is str", ("int", "float"), "00", "exact-type", accepted="00")
    atom("py", "full", "isinstance(v, int)", ("int", "bool"), "11", "instance")
    add(
        "py",
        "subtract-bool",
        "«aisinstance(v, int)» and «btype(v) is not bool»",
        [PY],
        "010000",
        [("instance", [0], "110000", None), ("exact-type", [0], "010000", "110000")],
        accepted="010000",
    )
    add(
        "py",
        "nested",
        "«atype(v) is not bool» and («bisinstance(v, int)» or «cv is None»)",
        [PY],
        "010001",
        [
            ("exact-type", [0], "011111", None),
            ("instance", [0], "010000", "011111"),
            ("none", [0], "000001", "001111"),
        ],
    )
    add(
        "py",
        "negation",
        "not («atype(v) is bytes» or «bv is None»)",
        [PY],
        "111100",
        [("exact-type", [0], "000010", None), ("none", [0], "000001", "111101")],
    )
    add(
        "py",
        "complement",
        "«atype(v) is int» or «btype(v) is not int»",
        [PY],
        "111111",
        [("exact-type", [0], "010000", None), ("exact-type", [0], "101111", "101111")],
    )
    add(
        "py",
        "never-read",
        "«av is not None» or «bisinstance(v, int)»",
        [("float", "str")],
        "11",
        [("none", [0], "11", None), ("instance", [0], "00", "00")],
    )
    pair = [("bool", "float", "int"), ("int", "bool", "str")]
    add(
        "py", "same", "«atype(v) is type(w)»", pair, "010000100", [("same-type", [0, 1], "010000100", None)]
    )
    add(
        "py",
        "axes",
        "«aisinstance(v, int)» and «btype(w) is bool»",
        pair,
        "010000010",
        [("instance", [0], "111000111", None), ("exact-type", [1], "010000010", "111000111")],
    )
    for lang in ("js", "ts", "tsx", "ets"):
        axis = ETS if lang == "ets" else JS

        def short(bits):
            return bits[: len(axis)]

        atom(
            lang,
            "number",
            'typeof v === "number"',
            axis,
            short("1000000"),
            "typeof",
            accepted=short("0100000"),
        )
        atom(lang, "literal-left", '"boolean" !== typeof v', axis, short("1101111"), "typeof")
        atom(lang, "null-type", "typeof v === 'object'", axis, short("0001000"), "typeof")
        atom(lang, "null", "v === null", axis, short("0001000"), "nullish")
        atom(lang, "undefined", "undefined !== v", axis, short("1111011"), "nullish")
        atom(lang, "undefined-type", "typeof v === 'undefined'", axis, short("0000100"), "typeof")
        atom(
            lang,
            "reordered",
            "typeof v === 'string'",
            ("null", "string", "number"),
            "010",
            "typeof",
            accepted="010",
        )
        add(
            lang,
            "nullish",
            "«av === null» || «bv === undefined»",
            [axis],
            short("0001100"),
            [
                ("nullish", [0], short("0001000"), None),
                ("nullish", [0], short("0000100"), short("1110111")),
            ],
        )
        add(
            lang,
            "empty",
            "«atypeof v === 'object'» && «bv !== null»",
            [axis],
            short("0000000"),
            [("typeof", [0], short("0001000"), None), ("nullish", [0], short("0000000"), short("0001000"))],
        )
        add(
            lang,
            "exhaustive",
            "«atypeof v !== 'string'» || «btypeof v === 'string'»",
            [axis],
            short("1111111"),
            [("typeof", [0], short("1011111"), None), ("typeof", [0], short("0100000"), short("0100000"))],
        )
        add(
            lang,
            "nested",
            "!(«atypeof v === 'boolean'») && («bv === null» || «ctypeof v === 'number'»)",
            [axis],
            short("1001000"),
            [
                ("typeof", [0], short("0010000"), None),
                ("nullish", [0], short("0001000"), short("1101111")),
                ("typeof", [0], short("1000000"), short("1100111")),
            ],
        )
        add(
            lang,
            "same-kind",
            "«atypeof v !== typeof w»",
            [("number", "null", "undefined"), ("undefined", "number", "null")],
            "101110011",
            [("same-typeof", [0, 1], "101110011", None)],
        )
        if lang != "ets":
            atom(lang, "symbol", "typeof v === 'symbol'", axis, "0000001", "typeof")
            atom(lang, "bigint", "typeof v !== 'bigint'", axis, "1111101", "typeof")
        if lang != "js":
            atom(
                lang,
                "declared-single",
                "typeof v === 'number'",
                ("number",),
                "1",
                "typeof",
                hints=["number"],
            )
            atom(
                lang,
                "declared-union",
                "v !== null",
                ("string", "null"),
                "10",
                "nullish",
                hints=["string | null"],
            )

    # Four independent axes of size four. A prefix contains the first 64 rows.
    axis = ("str", "int", "bool", "NoneType")
    allbits = "1" * 64 + "0" * 192
    add(
        "py",
        "max-product",
        "«atype(v) is str»",
        [axis] * 4,
        allbits,
        [("exact-type", [0], allbits, None)],
        accepted="0" * 256,
        group="boundary",
    )

    for label, expr, opts in (
        (
            "shadow-test",
            "isinstance(v, int)",
            dict(custom="def shade(v, isinstance):\n    return EXPRESSION", axes=[PY, PY]),
        ),
        (
            "shadow-type",
            "type(v) is str",
            dict(custom="def shade(type, v):\n    return EXPRESSION", axes=[PY, PY]),
        ),
        (
            "shadow-int",
            "isinstance(v, int)",
            dict(custom="def shade(v, int):\n    return EXPRESSION", axes=[PY, PY]),
        ),
        ("shadow-class", "type(v) is float", dict(lead="float = str\n")),
        ("function-name", "isinstance(v, bytes)", dict(custom="def bytes(v):\n    return EXPRESSION")),
        ("override", "type(v) is int", dict(lead="def shade(v):\n    return False\n")),
        ("module-alias", "isinstance(v, int)", dict(lead="isinstance = probe\n")),
        (
            "outer-local",
            "type(v) is int",
            dict(custom="def shade(v):\n    type = int\n    return EXPRESSION"),
        ),
        ("unused-unsafe", "type(v) is int or helper(v)", dict(axes=[("int",)])),
        ("class-symbol", "isinstance(v, Tone)", {}),
        ("mixed-tuple", "isinstance(v, (float, Tone))", {}),
        ("value-equality", "v == 0", {}),
        ("type-as-value", "type(v)", {}),
        ("open", "type(ghost) is int", {}),
        ("conversion", "type(int(v)) is int", {}),
        ("setter", "(v := 1) is None", {}),
        ("value-condition", "v and isinstance(v, str)", {}),
        ("decorator", "type(v) is bool", dict(lead="@wrap\n")),
        ("kwargs", "type(v) is int", dict(head="**v")),
        ("default", "v is None", dict(head="v = None")),
        ("narrow-hint", "type(v) is float", dict(hints=["int"])),
        ("unrecognized-type", "type(v) is int", dict(axes=[("bool", "object")])),
        (
            "multiline",
            "type(v) is int",
            dict(custom="def shade(v):\n    return EXPRESSION\n    return True"),
        ),
    ):
        add("py", label, expr, opts.pop("axes", [PY]), **opts)
    for lang in ("js", "ts", "tsx", "ets"):
        axis = ETS if lang == "ets" else JS
        for label, expr in (
            ("coercive", "v == null"),
            ("value-comparison", "v === false"),
            ("open", "typeof ghost === 'number'"),
            ("call", "typeof v === 'boolean' && draw(v)"),
            ("assign", "(v = null) === null"),
            ("unknown-tag", "typeof v === 'ink'"),
            ("member", "typeof v.shape === 'string'"),
            ("truthiness", "!v"),
        ):
            add(lang, label, expr, [axis])
        add(lang, "override", "typeof v === 'number'", [axis], lead="function shade() {return false;}\n")
        add(lang, "undefined-shadow", "v !== undefined", [axis], lead="const undefined = 1;\n")
        add(lang, "shadow-formal", "v === undefined", [axis, axis], names=["v", "undefined"])
        add(lang, "object-axis", "typeof v === 'object'", [("object", "null")])
        if lang != "js":
            add(lang, "domain-mismatch", "typeof v === 'string'", [("string", "number")], hints=["number"])
            add(lang, "dynamic", "typeof v === 'string'", [axis], hints=["any"])
            add(lang, "optional", "typeof v === 'string'", [axis], head="v?: string")
            add(
                lang,
                "alias",
                "typeof v === 'number'",
                [axis],
                hints=["Shade"],
                lead="type Shade = number;\n",
            )
    add("ets", "unknown-hint", "typeof v === 'number'", [ETS], hints=["unknown"])
    add("ets", "symbol-axis", "typeof v === 'symbol'", [JS], hints=["string | symbol"])
    for key, axes, opts in (
        ("missing", [PY], dict(mode="absent")),
        ("duplicate", [("str", "str")], {}),
        ("empty", [()], {}),
        ("wrong-count", [PY], dict(head="v, w")),
        ("accept-length", [PY], dict(accepted="00")),
        ("accept-code", [PY], dict(accepted="110x10")),
        ("foreign", [PY], dict(mode="foreign")),
        ("wrong-file", [PY], dict(mode="wrong-file")),
        ("bad-element", [("int", 1)], {}),
        ("five", [("str",)] * 5, {}),
        ("product", [PY] * 4, {}),
        ("work", [PY], dict(options=dict(max_work=1))),
        ("work-type", [PY], dict(options=dict(max_work=False))),
        ("work-increase", [PY], dict(options=dict(max_work=8193))),
    ):
        add("py", key, "type(v) is str", axes, group="contract", **opts)
    add("py", "depth", "not " * 40 + "(type(v) is int)", [PY], group="budget")
    add("js", "wide", " || ".join("typeof v === 'number'" for _ in range(40)), [JS], group="budget")
    add("ts", "size", "typeof v === 'number'", [JS], lead="/*" + " " * 18000 + "*/\n", group="budget")
    assert len({q["key"] for q in rows}) == len(rows)
    return rows


def score(q, v):
    errors = []

    def check(test, key):
        if not test:
            errors.append(key)

    try:
        check(
            v["kind"] == "type-partitions" and all(v[k] == z for k, z in q["function"].items()),
            "position-or-kind",
        )
        check(type(v["work"]) is int and 0 <= v["work"] <= 8192, "budget")
        truth = q["truth"]
        if truth is None:
            check(
                v["complete"] is False and v["status"] == v["verdict"] == "unknown" and v["reasons"],
                "refusal",
            )
            check(
                v["parameters"] == v["probes"] == []
                and all(
                    v[key] is None
                    for key in (
                        "inputs",
                        "counts",
                        "trueBits",
                        "falseBits",
                        "trueWitness",
                        "falseWitness",
                        "acceptance",
                    )
                ),
                "leaked-data",
            )
        else:
            check(
                v["complete"] is True and v["status"] == "exact" and v["assumptions"] and not v["reasons"],
                "exact",
            )
            for k, expected in truth.items():
                observed = v[k]
                if k == "probes":
                    check(len(expected) == len(observed), "probe-count")
                    observed = [{f: p[f] for f in t} for t, p in zip(expected, observed)]
                check(encode(observed) == encode(expected), k)
    except (TypeError, KeyError, ValueError):
        errors.append("shape")
    return errors


def previous(view, q):
    return view.at(q["file"], **q["expression"]["byteOffset"], facts=("truth", "declared_truth"))["facts"]


def candidate(view, q):
    from jstring import Inspector
    from jstring.type_partitions import describe, TypePartitionContract

    f = q["file"]
    pos = q["function"]["byteOffset"]
    node = view.evaluator.exact_node(f, **pos)
    if node is None:
        return dict(error="no exact function")
    unit = view._unit(node, view.evaluator.language_of(f))
    other = Inspector({f: q["text"]}).evaluator.exact_node(f, **pos) if q["mode"] == "foreign" else node
    contract = TypePartitionContract(
        f if q["mode"] != "wrong-file" else "Other.py",
        other,
        tuple(tuple(x) for x in q["axes"]),
        q["accepted"],
    )
    return describe(
        view._ensure_flow(),
        f,
        node,
        unit,
        contract=None if q["mode"] == "absent" else contract,
        **q["options"],
    )


def capture(data, run, reverse):
    from jstring import Inspector

    answers = {}
    totals = defaultdict(Counter)
    views = {}
    for q in (reversed(data) if reverse else data):
        f = q["file"]
        k = f, q["text"]
        if k not in views:
            views[k] = Inspector({f: q["text"]})
        view = views[k]
        item = {}
        for fn in ([previous, candidate] if run else [previous]):
            t = process_time_ns()
            try:
                value = fn(view, q)
            except Exception as exc:
                value = dict(error=type(exc).__name__)
            key = fn.__name__
            item[key] = value
            item[key + "Ns"] = process_time_ns() - t
        if run:
            item["errors"] = score(q, item["candidate"])
            totals[q["group"]]["fail" if item["errors"] else "pass"] += 1
        if q["truth"]:
            for old in ("truth", "declared_truth"):
                v = item["previous"].get(old, {})
                totals["prior-" + old][v.get("verdict", "unknown") if v.get("complete") else "unknown"] += 1
        answers[q["key"]] = item
    return dict(answers=answers, totals=dict(totals))


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    data = cases()
    if args.mode == "freeze":
        raw = encode(data)
        print(
            sha256(raw).hexdigest(),
            len(data),
            len(set(x["text"] for x in data)),
            Counter(x["group"] for x in data),
            sum(q["truth"]["inputs"] for q in data if q["truth"]),
        )
    else:
        frozen = Path("protocols/ledger.json").read_bytes()
        if frozen != encode(data):
            raise ValueError("frozen ledger mismatch")
        result = capture(json.loads(frozen), args.mode == "candidate", args.reverse)
        print(json.dumps(result["totals"], sort_keys=True))
        raw = encode(result)
    with args.out.open("xb") as stream:
        stream.write(raw)


if __name__ == "__main__":
    main()
