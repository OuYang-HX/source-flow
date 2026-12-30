"""Frozen Number-bit examples. The oracle manipulates mathematical bit strings only."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from time import perf_counter_ns

from .public_python_bindings import engine_digest
from .public_sql_lint import _digest, _save


BASELINE = "a51880453156d741d4373f638510ba521f94eedca3baef08a105396be43f5b53"
FROZEN = "27f074d45cdc1fb974e6e33fde0ddf6338797ce77692f5f65b19f64642a83109"
FACT = "number_bits"
_EXISTING = ("shifts", "representation", "conversions", "truth", "state")
_LANGS = {"javascript": "js", "typescript": "ts", "tsx": "tsx", "arkts": "ets"}
_MAX = 2**53 - 1
_STEPS = {"<<", ">>", ">>>"}


def _word(x):
    """Magnitude truncated toward zero, then the low 32 digits in base two."""
    return format(int(x) % 2**32, "032b")


def _read(word, unsigned=False):
    return int(word, 2) - (2**32 if word[0] == "1" and not unsigned else 0)


def _bits(text, token, *args):
    op = token.removesuffix("=")
    words = [_word(n) for n in args]
    inputs = []
    for i, (x, word) in enumerate(zip(args, words, strict=True)):
        unsigned = op == ">>>" or i == 1 and op in _STEPS
        inputs.append(dict(value=x, conversion="ToUint32" if unsigned else "ToInt32",
                           converted=_read(word, unsigned)))
    count = None
    a = words[0]
    if op in _STEPS:
        count = int(words[1][-5:], 2)
        if op == "<<":
            result = a[count:] + "0" * count
        else:
            result = (a[0] if op == ">>" else "0") * count + a[:32 - count]
    elif op == "~":
        result = "".join("1" if x == "0" else "0" for x in a)
    else:
        allowed = {"&": {"11"}, "^": {"10", "01"}, "|": {"10", "01", "11"}}[op]
        result = "".join("1" if x + y in allowed else "0" for x, y in zip(*words, strict=True))
    return dict(text=text, operator=token, operands=inputs, effectiveCount=count, value=_read(result, op == ">>>"))


def _ref(op, a, b=0):
    """One explicit mathematical convention independent of the bit-vector result."""
    if type(a) is not int or type(b) is not int:
        return None
    if op in _STEPS:
        if not 0 <= b <= 127 or op == ">>>" and a < 0:
            return None
        return a * 2**b if op == "<<" else a // 2**b
    return {"~": -1 - a, "&": a & b, "|": a | b, "^": a ^ b}[op]


def _domain(kind):
    a, b = {"int32": (-(2**31), 2**31 - 1), "uint32": (0, 2**32 - 1),
            "safe-integer": (-_MAX, _MAX)}[kind]
    return dict(type="number", kind=kind, lower=a, upper=b)


def _case(lang, name, prefix, selected, steps=(), math=None, *, value=None, stored=None,
          domain=None, bindings=(), params="", suffix="", typed=True, group="main"):
    annotation = ": number" if lang != "javascript" and typed else ""
    file = "Swatch." + _LANGS[lang]
    head = ("// 色盘\nfunction swatch(" + params + ")" + annotation + " {\n    "
            + prefix.replace("@", annotation) + ("\n    " if prefix else "") + "return ")
    text = head + selected + ";" + suffix + "\n}\n"
    source = text.encode()

    def location(start, size):
        return dict(file=file, line=source[:start].count(b"\n") + 1, byteOffset=dict(start=start, end=start + size))

    def site(needle):
        data = needle.encode()
        return location(source.index(data), len(data))

    answer = None
    if steps:
        actual = steps[-1]["value"] if value is None else value
        domain = domain or ("uint32" if steps[-1]["operator"].startswith(">>>") else "int32")
        operations = [dict(site=site(s["text"]), **{k: v for k, v in s.items() if k != "text"}) for s in steps]
        effect = "unknown" if math is None else "preserved" if math == actual else "changed"
        answer = dict(value=actual, storedValue=stored, mathValue=None if math is None else str(math),
                      domain=_domain(domain), operations=operations, bindings=[site(key) for key in bindings],
                      comparison=dict(required="mathematical-integer", effect=effect))
    return dict(key=lang + "/" + group + "/" + name, lang=lang, source=text, file=file,
                selection=location(len(head.encode()), len(selected.encode())), expected=answer)


def _direct(lang):
    # The last flag states whether this operation lies in the common,
    # non-wrapping ArkTS subset. No interpretation of an .ets suffix alone.
    for name, expr, op, args, common in (
        ("left-small", "5 << 3", "<<", (5, 3), True),
        ("signed-left", "-7 << 2", "<<", (-7, 2), True),
        ("right-small", "-15 >> 2", ">>", (-15, 2), True),
        ("unsigned-small", "768 >>> 4", ">>>", (768, 4), True),
        ("mask", "0x00_ff & 0b1010_0101", "&", (255, 165), True),
        ("or", "0o70 | 7", "|", (56, 7), True),
        ("xor", "-18 ^ 5", "^", (-18, 5), True),
        ("not", "~23", "~", (23,), True),
        ("sign", "1 << 31", "<<", (1, 31), False),
        ("wide", "3 << 32", "<<", (3, 32), False),
        ("negative", "15 << -1", "<<", (15, -1), False),
        ("full-count", "9 >> 4_294_967_297", ">>", (9, 4294967297), False),
        ("logical", "-3 >>> 1", ">>>", (-3, 1), False),
        ("unsigned-zero", "-1 >>> 0", ">>>", (-1, 0), False),
        ("boundary", "0x80000000 >> 1", ">>", (2**31, 1), False),
        ("wide-mask", "4294967339 & 255", "&", (2**32 + 43, 255), False),
        ("sign-or", "2147483648 | 0", "|", (2**31, 0), False),
        ("tiny-xor", "-4294967299 ^ 4", "^", (-(2**32) - 3, 4), False),
        ("not-wide", "~0xffffffff", "~", (2**32 - 1,), False),
        ("safe-edge", "9007199254740991 & 31", "&", (_MAX, 31), False),
        ("dyadic", "-6.75 | 0", "|", (-6.75, 0), False),
        ("dyadic-count", "24 >>> 1.5", ">>>", (24, 1.5), False),
        ("exact-power", "2.5e1 << 1", "<<", (25, 1), False),
        ("bound-count", "13 << 90", "<<", (13, 90), False),
    ):
        certain = common or lang != "arkts"
        yield _case(lang, name, "", expr, [_bits(expr, op, *args)] if certain else (), _ref(op, *args))


def _locals(lang):
    def case(*args, **options):
        return _case(lang, *args, **options)

    a = _bits("tint | 5", "|", 16, 5)
    yield case("init", "const tint@ = 16; const shade@ = tint | 5;", "shade", [a], 21, bindings=("tint", "shade"))
    yield case("assign", "let tint@ = 16;", "tint = tint | 5", [a], 21, stored=21, bindings=("tint",))
    yield case("copy", "const tint@ = 16; const shade@ = tint | 5; const ink@ = shade;", "ink",
               [a], 21, bindings=("tint", "shade", "ink"))
    yield case("replace", "let tint@ = 1; tint = 16; tint = tint | 5;", "tint", [a], 21, bindings=("tint",))
    yield case("saved", "let tint@ = 16; const ink@ = tint | 5; tint ^= 3;", "ink",
               [a], 21, bindings=("tint", "ink"))
    nested = "(tint | 5) << 3"
    yield case("nested", "const tint@ = 16;", nested, [a, _bits(nested, "<<", 21, 3)], 168, bindings=("tint",))
    yield case("sum", "const tint@ = 16;", "(tint | 5) + 7", [a], 28, value=28,
               domain="safe-integer", bindings=("tint",))
    for name, op, x, y in (("scale", "<<", 19, 2), ("right", ">>", -7, 1), ("logical", ">>>", 40, 2),
                          ("filter", "&", 121, 31), ("merge", "|", 18, 5), ("flip", "^", 11, 2)):
        expr = "tint " + op + "= " + str(y)
        step = _bits(expr, op + "=", x, y)
        yield case(name + "-assignment", f"let tint@ = {x};", expr, [step], _ref(op, x, y),
                   stored=step["value"], bindings=("tint",))
    setup = "let tint@ = 16; tint = tint | 5;"
    yield case("pre", setup, "++tint", [a], 22, value=22, stored=22, domain="safe-integer", bindings=("tint",))
    yield case("post", setup, "tint--", [a], 21, stored=20, bindings=("tint",))
    yield case("after-update", setup + " tint++;", "tint", [a], 22, value=22,
               domain="safe-integer", bindings=("tint",))
    yield case("snapshot", setup + " const old@ = tint++;", "old", [a], 21, bindings=("tint", "old"))
    source = "let tint@ = 1; tint <<= 34; tint |= 2;"
    chain = [_bits("tint <<= 34", "<<=", 1, 34), _bits("tint |= 2", "|=", 4, 2)]
    yield case("model-propagates", source, "tint", chain if lang != "arkts" else (), 2**34 + 2, bindings=("tint",))
    source = "let tint@ = -1; tint >>>= 0; tint++;"
    chain = [_bits("tint >>>= 0", ">>>=", -1, 0)]
    yield case("number-update", source, "tint", chain if lang != "arkts" else (), value=2**32,
               domain="safe-integer", bindings=("tint",))
    note = "const tint = 16;"
    yield case("no-hint", note, "tint | 5", [] if lang == "arkts" else [a], 21,
               typed=False, bindings=("tint",))


def _controls(lang):
    hint = "" if lang == "javascript" else ": number"
    for key, prefix, expr in (
        ("rounded", "", "0.1 | 0"),
        ("precision", "", "9007199254740993 >>> 0"),
        ("overflow", "", "1e400 ^ 7"),
        ("limit", "", "(9007199254740991 + 2) & 7"),
        ("negative-zero", "", "-0 >>> 0"),
        ("non-finite", "", "NaN | 0"),
        ("call", "", "Math.round(2.5) ^ 3"),
        ("alias", "const shades = [4, 5];", "shades[0] << 1"),
        ("effect", "let tint@ = 3;", "(tint++) | tint"),
        ("dead", "return 4;", "3 | 1"),
    ):
        yield _case(lang, key, prefix, expr)
    yield _case(lang, "input", "", "tint | 2", params="tint" + hint)
    yield _case(lang, "branch", "let tint@ = 3; if (width > 1) tint = 9;", "tint ^ 7", params="width" + hint)
    if lang == "javascript":
        yield _case(lang, "mixed", "", "3n ^ 2")
        yield _case(lang, "coercion", "", "'7' & 3")
    if lang != "arkts":
        yield _case(lang, "big", "", "3n << 1n", typed=False)
    else:
        yield _case(lang, "other-width", "const tint: int = 7;", "tint ^ 5")


def _edits(lang):
    for i, n in enumerate((3, 5, None, 3)):
        lit = "0.1" if n is None else str(n)
        expr = "count << 2"
        yield _case(lang, str(i), f"const count@ = {lit};", expr, [_bits(expr, "<<", n, 2)] if n else (),
                    n * 4 if n else None, bindings=("count",), group="edit")


def _data():
    rows = [q for lang in _LANGS for q in (*_direct(lang), *_locals(lang), *_controls(lang))]
    history = {lang: list(_edits(lang)) for lang in _LANGS}
    if len({r["key"] for r in rows}) != len(rows) or len({(r["file"], r["source"]) for r in rows}) != len(rows):
        raise ValueError("duplicate key or source in one grammar")
    return rows, history


def inventory():
    rows, history = _data()
    if _digest([rows, history]) != FROZEN:
        raise ValueError("input or answer drift")
    return dict(sha256=FROZEN, rows=rows, history=history)


def classify(row, answer, required):
    if (answer.get("kind") != "number-bits" or answer.get("comparison") is not None
            or any(answer.get(k) != row["selection"][k] for k in ("byteOffset", "line"))):
        return "misaligned"
    expected = row["expected"]
    comparison = expected["comparison"] if expected and answer.get("complete") else None
    if _digest(required) != _digest(dict(answer, comparison=comparison)):
        return "contract-drift"
    if answer.get("complete") is False:
        if (not answer.get("reasons") or answer.get("operations") != [] or answer.get("evidence") != []
                or any(answer.get(k) is not None for k in ("domain", "value", "storedValue", "mathValue"))):
            return "invalid-unknown"
        return "protected" if expected is None else "missed"
    if expected is None:
        return "overclaim"
    if answer.get("complete") is not True or answer.get("reasons") != [] or not answer.get("assumptions"):
        return "invalid"
    for key in ("value", "storedValue", "mathValue", "domain", "operations"):
        if key not in answer or _digest(answer[key]) != _digest(expected[key]):
            return "wrong-" + key
    bindings, seen = [], set()
    source = row["source"].encode()
    for item in answer["evidence"]:
        point = item["byteOffset"]
        start, end = point["start"], point["end"]
        if (item["file"] != row["file"] or not 0 <= start < end <= len(source)
                or item["line"] != source[:start].count(b"\n") + 1 or set(item) != {"file", "role", "line", "byteOffset"}):
            return "bad-evidence"
        seen.add(item["role"])
        if item["role"] == "binding":
            bindings.append({k: v for k, v in item.items() if k != "role"})
    if (not {"operator", "literal"} <= seen or any(point not in bindings for point in expected["bindings"])):
        return "missing-evidence"
    return "exact"


def _query(view, row, baseline, *, contract=False):
    file, span = row["file"], row["selection"]["byteOffset"]
    if baseline:
        report = view.at(file, **span, facts=",".join(_EXISTING))
        if any(report.get(k) != v for k, v in row["selection"].items()):
            raise ValueError("position mismatch")
        return {k: {p: v for p, v in fact.items() if p in {"complete", "kind", "value", "reasons",
                                                             "effectiveCount", "verdict"}}
                for k, fact in report["facts"].items()}
    from jstring.inspection import FACTS
    if FACT in FACTS:
        if contract:
            return view.assess(file, **span, fact=FACT, contract={"required": "mathematical-integer"})["facts"][FACT]
        return view.at(file, **span, facts=FACT)["facts"][FACT]
    from jstring.number_bits import NumberBitsContract, describe
    from jstring.structure import enclosing
    node = view.evaluator.exact_node(file, **span)
    req = NumberBitsContract(file, node, "mathematical-integer") if contract else None
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), row["lang"]), contract=req)


def measure(*, baseline=False, reverse=False):
    import jstring
    root = Path(jstring.__file__).parent
    engine = engine_digest(root)
    if baseline and engine != BASELINE:
        raise ValueError("baseline changed")
    data = inventory()
    times = Counter()

    def run(row, before=None, *, edit=False):
        lane = "new" if not edit else "edit" if before else "fresh-edit"
        record = dict(key=row["key"], lang=row["lang"])
        view = None
        try:
            source = {row["file"]: row["source"]}
            start = perf_counter_ns()
            view = before.updated(source) if before else jstring.Inspector(source)
            answer = _query(view, row, baseline)
            times[lane] += perf_counter_ns() - start
            record["answer"] = deepcopy(answer)
            if not baseline:
                start = perf_counter_ns()
                required = _query(view, row, False, contract=True)
                times[lane + "-contract"] += perf_counter_ns() - start
                record["required"] = deepcopy(required)
            start = perf_counter_ns()
            again = _query(view, row, baseline)
            times[lane + "-repeat"] += perf_counter_ns() - start
            if again != record["answer"]:
                record["grade"] = "unstable"
            elif baseline:
                state = answer["state"]
                if state.get("complete") and row["expected"]:
                    record["grade"] = ("available" if _digest(state.get("value")) ==
                                       _digest(row["expected"]["value"]) else "different")
                else:
                    record["grade"] = "outside" if not row["expected"] else "unknown"
            else:
                record["grade"] = classify(row, answer, required)
        except Exception as exc:
            record.update(grade="error", reason=type(exc).__name__)
        return view, record

    source = data["rows"][::-1] if reverse else data["rows"]
    rows = sorted((run(r)[1] for r in source), key=lambda r: r["key"])
    history = []
    for versions in data["history"].values():
        saved, prev = [], None
        for row in versions:
            prev, current = run(row, prev, edit=True)
            current["coldEqual"] = current == run(row, edit=True)[1] if saved else None
            saved.append((row, prev, current))
            history.append(current)
        for row, view, current in saved:
            try:
                current["unchanged"] = current["answer"] == _query(view, row, baseline)
            except Exception:
                current["unchanged"] = False
    if engine_digest(root) != engine:
        raise ValueError("engine changed")
    detail = ({k: sum(r.get("answer", {}).get(k, {}).get("complete") is True for r in rows) for k in _EXISTING}
              if baseline else Counter(r["required"]["comparison"]["effect"] for r in rows if r["grade"] == "exact"))
    return dict(engineSha256=engine, inputSha256=FROZEN, baseline=baseline, reverse=reverse,
                detail=detail, grades=Counter(r["grade"] for r in rows),
                languages={lang: Counter(r["grade"] for r in rows if r["lang"] == lang) for lang in _LANGS},
                historyGrades=Counter(r["grade"] for r in history), unchanged=sum(r["unchanged"] for r in history),
                equivalent=sum(r["coldEqual"] is True for r in history), responseSha256=_digest([rows, history]),
                rows=rows, history=history, timesMs={k: round(v / 1e6, 3) for k, v in times.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "baseline", "candidate"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    result = inventory() if args.mode == "freeze" else measure(baseline=args.mode == "baseline", reverse=args.reverse)
    _save(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"rows", "history"}}, sort_keys=True))


if __name__ == "__main__":
    main()
